// SPDX-License-Identifier: GPL-3.0-or-later
// The Light Output of the Flat Panel Port: a current sink in the cathode of the LEDs, pin 3, whose anode hangs on the
// 12 V supply of the port, pin 2 (REQ-FP). The voltage on pin 3 tells how much heat the sink makes, and what is wrong.
#pragma once

#include <cstdint>

#include "upbox/frame.h"
#include "upbox/input.h"
#include "upbox/mcu.h"
#include "upbox/settings.h"

namespace upbox {

class LightPort {
 public:
  enum class State : std::uint8_t { kDone, kBusy, kFailed };
  static constexpr std::uint32_t kFullCode = 4095;

  // Nominal current of the sink in uA per volt at the setpoint pin.
  virtual std::uint32_t ua_per_volt() const = 0;
  // The setpoint, as a part of the MCU's supply. 0 disconnects the pin, and a resistor holds the sink off.
  virtual void set(std::uint16_t code) = 0;
  // Measures the voltage behind the divider on pin 3 now, once. For the tick only. False: no value.
  virtual bool sense_uv(std::int32_t& uv) = 0;
  // Starts to switch the supply of the port and of the sink's amplifier, over the internal I2C bus.
  virtual void switch_supply(bool on) = 0;
  virtual State state() = 0;  // of that
  // Keeps LightOutput::tick() out while the main loop changes something. Not nested.
  virtual void lock() = 0;
  virtual void unlock() = 0;

 protected:
  ~LightPort() = default;
};

// Voltage on pin 3 in mV, behind 100 kOhm and 15 kOhm. The product is at most 3.6e6 * 23 = 8.3e7.
constexpr std::int32_t light_pin_mv(std::int32_t uv) { return uv * 23 / 3000; }

// The highest current at 0.6 W in the sink, in 0.1 mA (FW-42).
constexpr std::int32_t kLightMost = 1500;
constexpr std::int32_t light_power_cap(std::int32_t mv) { return mv <= 4000 ? kLightMost : 6000000 / mv; }

// Setpoint codes per 0.1 mA, times 65536. `gain` is `cal.light`: the real current per nominal current, in per mille.
// The numerator is 65536 * 4095 * 100 uA * 1000 mV/V * 1000 = 2.7e16, and the result at most 3.0e5 at 800 and 2.4 V.
constexpr std::uint32_t light_scale(std::uint32_t ua_per_volt, std::int32_t gain, std::int32_t supply_mv) {
  return static_cast<std::uint32_t>(std::uint64_t{65536} * LightPort::kFullCode * 100 * 1000 * 1000 /
                                    (std::uint64_t{ua_per_volt} * static_cast<std::uint32_t>(gain) *
                                     static_cast<std::uint32_t>(supply_mv)));
}
constexpr std::uint16_t light_code(std::int32_t current, std::uint32_t scale) {
  const std::uint32_t code = (static_cast<std::uint32_t>(current) * scale + 32768) >> 16;  // at most 1500 * 3.0e5 = 4.5e8
  return static_cast<std::uint16_t>(code > LightPort::kFullCode ? LightPort::kFullCode : code);
}

class LightOutput {
 public:
  enum class State : std::uint8_t { kOff = 0, kOn = 1, kLimited = 2, kFault = 3 };  // `:80#`
  struct Reading {
    State state;
    std::int32_t set, actual;  // 0.1 mA. `actual` is what the sink is set to, not measured
  };

  LightOutput(LightPort& port, const Settings& settings, const InputPort& input, const McuPort& mcu)
      : port_(port), settings_(settings), input_(input), mcu_(mcu) {}

  // Once, after the settings were read. The light is off after every start, and stays off in safe mode (FW-05).
  void start(bool safe) { safe_ = safe; }

  // Every millisecond, on the box from an interrupt. `powered`: 12 V is there.
  void tick(bool powered);

  // The main loop calls this all the time. True while it uses the internal I2C bus. `may_start`: nobody else does.
  bool poll(std::uint32_t now_ms, bool may_start);
  bool on_bus() const { return switching_; }

  Reading read() const;
  bool faulty() const { return fault_; }
  protocol::Error set(std::int32_t current, bool powered);  // 0.1 mA, 0: off
  void clear();                                             // the light stays off
  void stop();                                              // before a restart

 private:
  // Before any current: pin 2 is up within 200 ms (FP-06), and pin 3 follows. Also after a doubt(), where it leaves time
  // for a new measurement of the input: rail_mv_ can be 200 ms old.
  static constexpr std::uint32_t kSettleMs = 250;
  static constexpr std::uint32_t kMeasureMs = 100;
  static constexpr std::uint32_t kRetryMs = 100;  // when the I/O expander did not answer
  // LEDs drop 2.5 V or more, also at the 0.1 mA through the divider. Half of that is 1.3 V, and the reading is wrong by
  // 0.5 V at most.
  static constexpr std::int32_t kNearRailMv = 1300;
  static constexpr std::int32_t kNothingMv = 500;  // a 9.5 V panel leaves 1.3 V at 11 V
  // Together with the 3 ms of the filter on pin 3 and the 2.5 ms of the one on the setpoint, a short is cut in 10 ms.
  static constexpr int kShortTicks = 2;
  static constexpr int kNothingTicks = 5;
  static constexpr int kBlindTicks = 10;
  static constexpr int kRaiseTicks = 1000;  // several periods of a Dew Channel's PWM, which moves the 12 V
  static constexpr std::int32_t kSupplyStepMv = 8;  // 0.25 %: noise of the MCU's supply does not move the light

  bool wanted() const { return set_ > 0; }
  void apply(std::int32_t current);
  void off();
  void latch();
  void doubt();
  void judge(std::int32_t mv);
  void limit(std::int32_t mv);
  void measure();

  LightPort& port_;
  const Settings& settings_;
  const InputPort& input_;
  const McuPort& mcu_;
  bool safe_ = false;

  // Shared with the tick.
  volatile bool fault_ = false;
  std::int32_t set_ = 0;     // as commanded, 0 after a fault
  std::int32_t actual_ = 0;
  bool ready_ = false;       // the supply is up, and rail_mv_ and scale_ are known
  bool suspect_ = false;     // it looked like a short, and the input was not measured again since
  bool doubted_ = false;     // the main loop has not seen that yet
  bool changed_ = false;     // a new command: no need to go up slowly
  std::uint32_t scale_ = 0;
  std::int32_t reach_ = 0;   // the current at the highest setpoint
  std::int32_t rail_mv_ = 0;
  int short_ticks_ = 0, nothing_ticks_ = 0, blind_ticks_ = 0, raise_ticks_ = 0;
  std::int32_t lowest_ = 0;  // cap since the last change

  // Of the main loop.
  bool switching_ = false;
  bool switching_to_ = false;
  bool supplied_ = false;
  bool unknown_ = false;  // the last switching failed
  std::uint32_t since_ms_ = 0;  // the last switching, or doubt()
  bool measured_ = false;        // since the light was switched on
  std::uint32_t measured_ms_ = 0;
  std::int32_t supply_mv_ = 0;
  std::int32_t gain_ = 0;
};

}  // namespace upbox

// SPDX-License-Identifier: GPL-3.0-or-later
// The whole control layer behind one object: the firmware's main loop and the simulator (fw/sim) both run this.
// A new function adds its control code here and its hardware interface to the constructor.
#pragma once

#include <cstddef>
#include <cstdint>

#include "upbox/ambient.h"
#include "upbox/dew_channels.h"
#include "upbox/dew_control.h"
#include "upbox/dew_probe.h"
#include "upbox/dew_reducer.h"
#include "upbox/fan_output.h"
#include "upbox/flat_panel.h"
#include "upbox/input.h"
#include "upbox/input_guard.h"
#include "upbox/inside_air.h"
#include "upbox/light_output.h"
#include "upbox/mcu.h"
#include "upbox/motion.h"
#include "upbox/motor_drivers.h"
#include "upbox/motor_moves.h"
#include "upbox/position_store.h"
#include "upbox/power_outputs.h"
#include "upbox/session.h"
#include "upbox/settings.h"
#include "upbox/settings_store.h"
#include "upbox/status_leds.h"
#include "upbox/stepper.h"

namespace upbox {

// The byte stream from the Host. Answers go out through Board::send.
class HostPort {
 public:
  // True once after a Host opened the port or changed its settings. Drops everything received before that and
  // every unsent answer.
  virtual bool session_begun() = 0;
  virtual bool connected() const = 0;  // false once the cable is out
  virtual std::size_t room() = 0;  // free space for answers
  virtual int read() = 0;          // next byte or -1

 protected:
  ~HostPort() = default;
};

class Control {
 public:
  Control(EepromPort& eeprom, PowerOutputPort& outputs, DewChannelPort& dew, LightPort& light,
          PanelSupplyPort& panel_supply, ServoPort& servo, MotorSupplyPort& motor_supply, MotorPort& motors, StepPort& steps, const HomeSwitchPort& home_switches, FanPort& fan, LedPort& leds, InputSwitchPort& input_switch, const InputPort& input, const AmbientReader& ambient, const ProbePort& probes, const InsideAirReader& inside_air,
          const McuPort& mcu, HostPort& host, Board& board)
      : host_(host),
        board_(board),
        store_(eeprom),
        outputs_(outputs, settings_),
        dew_(dew, settings_),
        dew_control_(dew_, settings_, ambient, probes),
        light_(light, settings_, input, mcu),
        panel_(panel_supply, servo, light_, settings_, input),
        motors_(motor_supply, motors, settings_, input, stepper_),
        positions_(eeprom, settings_),
        stepper_(steps, motors_, settings_, positions_, home_switches),
        moves_(stepper_, positions_, motors_, settings_),
        fan_(fan, settings_, mcu),
        input_(input, settings_),
        guard_(input_switch, input, input_, settings_, eeprom),
        reducer_(dew_, guard_, settings_),
        leds_(leds, settings_),
        session_(settings_, store_, outputs_, dew_, light_, panel_, motors_, fan_, input_, guard_, ambient, probes, inside_air, mcu, moves_,
                 board) {
#ifdef UPBOX_COIL
    session_.stepper = &stepper_;
#endif
  }

  // Once, before the first poll: reads the stored settings, except in safe mode, and sets the Power Outputs and
  // Dew Channels.
  void start();

  // The main loop calls this all the time. `bus_free`: nobody else uses the I2C bus, so a command may start.
  void poll(std::uint32_t now_ms, bool bus_free);

  // Slow control, which poll() does too. The simulator calls it in every millisecond of the box.
  void regulate(std::uint32_t now_ms) {
    dew_control_.poll(now_ms, outputs_powered(board_));
    guard_.poll(now_ms, board_.power_good());
    reducer_.poll();
    // The servo starts again after a loss of 12 V that only tick() sees, and is silent until then.
    const bool lost = fan_.take_loss();
    panel_.regulate(now_ms, board_.power_good() && !lost);
    const bool good = board_.power_good();  // once: a loss between two calls would show in one of them only
    motors_.regulate(now_ms, good);
    stepper_.regulate(now_ms, good);
  }

  // Every millisecond, on the box from an interrupt: what must not wait for the main loop.
  void tick(std::uint32_t now_ms) {
    const bool good = board_.power_good();
    const bool powered = good || board_.safe_mode();  // outputs_powered(), without asking twice
    outputs_.tick(now_ms, powered, powered || board_.switched_through());
    dew_.tick(now_ms, powered);
    light_.tick(powered);
    fan_.tick(good);
    stepper_.tick(good);
    motors_.tick(good);
    if (!board_.safe_mode()) stepper_.look_home();
  }

  // The interrupt of the step timers.
  void step() { stepper_.on_timer(); }

  // The supply of the light and the servo, which the I/O expander on the internal I2C bus switches. The main loop calls it
  // all the time, but not in safe mode. True while it uses the bus. `may_start`: nobody else does.
  bool poll_light(std::uint32_t now_ms, bool may_start) {
    return light_.poll(now_ms, may_start && !panel_.on_bus()) || panel_.poll(now_ms, may_start);
  }
  bool light_on_bus() const { return light_.on_bus() || panel_.on_bus(); }

  // The supply of the motor drivers, which the I/O expander switches too: the same rules.
  bool poll_motors(std::uint32_t now_ms, bool may_start) { return motors_.poll(now_ms, may_start); }
  bool motors_on_bus() const { return motors_.on_bus(); }

  // The fan, whose supply the I/O expander switches too: the same rules.
  bool poll_fan(std::uint32_t now_ms, bool may_start) { return fan_.poll(now_ms, may_start, board_.power_good()); }
  bool fan_on_bus() const { return fan_.on_bus(); }

  // Stores the current of an input latch, on the same bus: the same rules, and before all others, so that the value is
  // there before somebody pulls the plug (FW-16).
  bool poll_trip(std::uint32_t now_ms, bool may_start) { return guard_.poll_store(now_ms, may_start); }
  bool trip_on_bus() const { return guard_.on_bus(); }

  // Stores where the motors stand, on the same bus: the same rules, and right after the trip, because a move waits for it.
  bool poll_positions(std::uint32_t now_ms, bool may_start) { return positions_.poll(now_ms, may_start); }
  bool positions_on_bus() const { return positions_.on_bus(); }

  // The status LEDs, on the same bus: the same rules, but the main loop calls it in safe mode too.
  bool poll_leds(std::uint32_t now_ms, bool may_start) {
    return leds_.poll(now_ms, may_start,
                      {board_.safe_mode() || store_.fault(), session_.faults() != 0, board_.power_good(),
                       session_.identified() && host_.connected()});
  }
  bool leds_on_bus() const { return leds_.on_bus(); }

  // True while no save runs, so another user may take the I2C bus.
  bool bus_idle() const { return session_.ready(); }

 private:
  HostPort& host_;
  Board& board_;
  Settings settings_;
  SettingsStore store_;
  PowerOutputs outputs_;
  DewChannels dew_;
  DewControl dew_control_;
  LightOutput light_;
  FlatPanel panel_;
  MotorDrivers motors_;
  PositionStore positions_;
  Stepper stepper_;
  MotorMoves moves_;
  FanOutput fan_;
  InputMeter input_;
  InputGuard guard_;
  DewReducer reducer_;
  StatusLeds leds_;
  Session session_;
};

}  // namespace upbox

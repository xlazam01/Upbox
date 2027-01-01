// SPDX-License-Identifier: GPL-3.0-or-later
// The Host's session: reads bytes, runs commands, answers each one (docs/PROTOCOL.md).
#pragma once

#include <cstddef>
#include <cstdint>

#include "upbox/ambient.h"
#include "upbox/dew_channels.h"
#include "upbox/dew_probe.h"
#include "upbox/fan_output.h"
#include "upbox/flat_panel.h"
#include "upbox/frame.h"
#include "upbox/input.h"
#include "upbox/input_guard.h"
#include "upbox/inside_air.h"
#include "upbox/light_output.h"
#include "upbox/mcu.h"
#include "upbox/motion.h"
#include "upbox/motor_drivers.h"
#include "upbox/power_outputs.h"
#include "upbox/reply.h"
#include "upbox/settings.h"
#include "upbox/settings_store.h"
#ifdef UPBOX_COIL
#include "upbox/stepper.h"
#endif

namespace upbox {

// What the session needs from the board around it.
class Board {
 public:
  enum class Restart : std::uint8_t { kFirmware, kBootloader };

  virtual void send(const char* text, std::size_t size) = 0;
  virtual void restart(Restart into) = 0;  // sends what is queued first
  virtual const char* model() const = 0;
  virtual const char* firmware() const = 0;
  virtual const char* serial() const = 0;
  virtual bool power_good() const = 0;     // 12 V present and switched through
  // The second half of that alone, as new as the pin: a loss in which the input was measured below 9 V hides the next ones
  // from power_good() for 0.1 s. Also true when the hot-swap controller has no supply at all.
  virtual bool switched_through() const = 0;
  virtual bool crystal_ok() const = 0;
  virtual bool safe_mode() const = 0;      // started without the I2C devices (FW-05)
  virtual std::uint8_t reset_flags() const = 0;
  virtual std::uint8_t last_marker() const = 0;

 protected:
  ~Board() = default;
};

// Safe mode uses the I2C bus for the status LEDs alone, so it cannot tell whether 12 V is there. The outputs keep working (FW-05).
inline bool outputs_powered(const Board& board) { return board.power_good() || board.safe_mode(); }

class Session {
 public:
  Session(Settings& settings, SettingsStore& store, PowerOutputs& outputs, DewChannels& dew, LightOutput& light, FlatPanel& panel, MotorDrivers& motors, FanOutput& fan,
          const InputMeter& input, InputGuard& guard, const AmbientReader& ambient, const ProbePort& probes, const InsideAirReader& inside_air,
          const McuPort& mcu, Motion& motion, Board& board)
      : settings_(settings), store_(store), outputs_(outputs), dew_(dew), light_(light), panel_(panel), motors_(motors), fan_(fan), input_(input), guard_(guard), ambient_(ambient),
        probes_(probes), inside_air_(inside_air), mcu_(mcu), motion_(motion), board_(board) {}

  // A Host opened the port or changed its settings, or the cable went: lock until the next identify.
  void port_opened();

  // Nobody is at the other end now: a profile that is being stored is given up. May be called all the time.
  void host_gone();

  // Feed bytes only while ready(): a command that is still working has not been answered yet.
  bool ready() const { return !saving_; }
  void feed(std::uint8_t byte);
  void poll(std::uint32_t now_ms);

  bool identified() const { return identified_; }  // also after the cable went
  std::uint32_t faults() const;                    // of `:33#`: what is latched off or in a fault

#ifdef UPBOX_COIL
  Stepper* stepper = nullptr;  // for `:78`
#endif

 private:
  using Error = protocol::Error;

  void run(int number, const char* params);
  void answer(const Reply& reply);
  void answer(Error error);  // kNone: OK
  void describe(const char* params);
  void get(const char* key);
  Error set(const char* params);
  void apply_settings();
  Error begin_load(const char* params);
  Error commit_load(const char* params);  // kNone: the save has started
  void active_profile();
  Error clear_error(const char* params);
  void power_outputs();
  Error switch_output(const char* params);
  Error clear_output(const char* params);
  void input();
  void dew_channels();
  Error set_dew_channel(const char* params);
  Error clear_dew_channel(const char* params);
  void flat_panel();
  Error set_light(const char* params);
  Error test_servo(const char* params);
  void servo();
  void stepper_channel(const char* params);
  Error move(int number, const char* params);
  Error halt_motor(const char* params);
  Error home_motor(const char* params);
  Error clear_motors(const char* params);
#ifdef UPBOX_COIL
  void move_motor(const char* params);
#endif
  void fan();
  void ambient();
  void housekeeping();
  bool inside_air_hot() const;
  bool driver_hot() const;
  std::uint32_t flags() const;

  Settings& settings_;
  SettingsStore& store_;
  PowerOutputs& outputs_;
  DewChannels& dew_;
  LightOutput& light_;
  FlatPanel& panel_;
  MotorDrivers& motors_;
  FanOutput& fan_;
  const InputMeter& input_;
  InputGuard& guard_;
  const AmbientReader& ambient_;
  const ProbePort& probes_;
  const InsideAirReader& inside_air_;
  const McuPort& mcu_;
  Motion& motion_;
  Board& board_;
  protocol::FrameParser parser_;
  bool identified_ = false;
  bool saving_ = false;
  bool answer_save_ = false;
  bool unsaved_[2] = {false, false};  // [scope]
  Settings loading_;                  // the profile that `:54` began
  bool load_open_ = false;            // `:52` goes to loading_
  bool saving_load_ = false;          // the save is that of `:55`
  Error sticky_ = Error::kNone;
  const char* refused_ = "";  // `:58#`
  char unknown_key_[protocol::kMaxCommand + 1];
};

}  // namespace upbox

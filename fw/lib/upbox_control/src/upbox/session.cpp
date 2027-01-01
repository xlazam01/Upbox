// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/session.h"

#include <cstring>

#include "upbox/profile.h"

namespace upbox {

namespace {

constexpr std::uint32_t kCapabilities = 1U << 1 | 1U << 3 | 1U << 4;  // motors, sensors and profiles (PROTOCOL, `:32#`)

// Exactly eight upper-case hex digits.
bool parse_crc(const char* text, std::uint32_t& crc) {
  crc = 0;
  for (int i = 0; i < 8; ++i) {
    const char c = text[i];
    const bool digit = c >= '0' && c <= '9';
    if (!digit && (c < 'A' || c > 'F')) return false;
    crc = (crc << 4) | static_cast<std::uint32_t>(digit ? c - '0' : c - 'A' + 10);
  }
  return text[8] == '\0';
}

}  // namespace

void Session::port_opened() {
  parser_.reset();
  identified_ = false;
  answer_save_ = false;  // a save in progress completes, but its Host is gone
  load_open_ = false;
  host_gone();
}

void Session::host_gone() {
  if (saving_ && saving_load_) store_.cancel_profile();
}

void Session::feed(std::uint8_t byte) {
  switch (parser_.feed(byte)) {
    case protocol::FrameParser::Event::kNone:
      return;
    case protocol::FrameParser::Event::kBad:
      answer(identified_ ? Error::kBadFormat : Error::kNotIdentified);
      return;
    case protocol::FrameParser::Event::kCommand:
      run(parser_.number(), parser_.params());
      return;
  }
}

void Session::poll(std::uint32_t now_ms) {
  if (guard_.store_failed()) sticky_ = Error::kEeprom;
  if (motors_.take_failure()) sticky_ = Error::kDriver;
  if (motion_.take_timeout()) sticky_ = Error::kMoveTimeout;
  if (motion_.take_store_failure()) sticky_ = Error::kEeprom;
  if (!saving_) return;
  const SettingsStore::Result r = store_.poll(now_ms);
  if (r == SettingsStore::Result::kBusy) return;
  saving_ = false;
  Error error = Error::kNone;
  if (r == SettingsStore::Result::kSaved) {
    if (saving_load_) {
      for (int channel = 1; channel <= 3; ++channel) {
        if (axis_changed(settings_, loading_, channel)) motion_.distrust_position(channel);
      }
      settings_.take_profile(loading_);
      apply_settings();
      load_open_ = false;
    } else {
      unsaved_[static_cast<int>(Scope::kBox)] = false;
    }
    unsaved_[static_cast<int>(Scope::kProfile)] = false;
  } else if (r == SettingsStore::Result::kCancelled) {
    error = Error::kProfileRefused;
    load_open_ = false;
  } else {
    error = sticky_ = Error::kEeprom;
  }
  if (answer_save_) answer(error);
  answer_save_ = false;
}

void Session::answer(const Reply& reply) {
  Reply line = reply;
  line.text("#");
  board_.send(line.data(), line.size());
}

void Session::answer(Error error) {
  Reply r;
  if (error == Error::kNone) {
    r.text("OK");
  } else {
    r.text("ERR,").number(static_cast<int>(error));
  }
  answer(r);
}

std::uint32_t Session::flags() const {
  std::uint32_t f = 0;
  if (board_.power_good()) f |= 1U << 0;
  if (guard_.warning()) f |= 1U << 1;
  if (dew_.reduced(1) || dew_.reduced(2)) f |= 1U << 2;
  if (store_.fault() || board_.safe_mode()) f |= 1U << 4;
  if (board_.safe_mode()) f |= 1U << 5;
  if (unsaved_[0] || unsaved_[1]) f |= 1U << 6;
  if (profile_modified(settings_)) f |= 1U << 7;
  if (inside_air_hot() || driver_hot()) f |= 1U << 8;
  if (!board_.crystal_ok()) f |= 1U << 9;
  return f;
}

std::uint32_t Session::faults() const {
  return outputs_.latched() | static_cast<std::uint32_t>(dew_.latched()) << 4 | (panel_.supply_faulty() ? 1U << 10 : 0U) |
         (light_.faulty() ? 1U << 11 : 0U) | (panel_.servo_faulty() ? 1U << 17 : 0U) |
         (motors_.supply_faulty() ? 1U << 8 : 0U) | (motors_.fed_back() ? 1U << 18 : 0U) | (motors_.faulty(1) ? 1U << 14 : 0U) | (motors_.faulty(2) ? 1U << 15 : 0U) |
         (fan_.faulty() ? 1U << 12 : 0U) | (guard_.latched() ? 1U << 13 : 0U);
}

void Session::run(int number, const char* params) {
  if (!identified_ && number != 25 && number != 32) return answer(Error::kNotIdentified);

  // Commands without parameters refuse any, so a garbled one never acts.
  switch (number) {
    case 22: case 23: case 24: case 25: case 30: case 31: case 32: case 33: case 40: case 46: case 50: case 56:
    case 57: case 58: case 60: case 63: case 64: case 65: case 80: case 86: case 88: case 89: case 90:
      if (*params != '\0') return answer(Error::kBadParameter);
      break;
    default:
      break;
  }

  switch (number) {
    case 22:
    case 31:
      if (motion_.moving() || !motion_.settled()) return answer(Error::kBusy);
      light_.stop();
      panel_.stop();
      motors_.stop();
      answer(Error::kNone);
      board_.restart(number == 22 ? Board::Restart::kFirmware : Board::Restart::kBootloader);
      return;
    case 23:
      if (board_.safe_mode()) return answer(Error::kNotAvailable);  // the stored settings were not read
      store_.start_save(settings_);
      saving_load_ = false;
      saving_ = true;
      answer_save_ = true;
      return;
    case 24:
      if (motion_.moving()) return answer(Error::kBusy);
      for (std::size_t i = 0; i < kSettingCount; ++i) {
        const Key key = static_cast<Key>(i);
        const int channel = axis_of(key);
        if (channel != 0 && settings_.value(key) != setting_def(key).def) motion_.distrust_position(channel);
      }
      settings_.reset(Scope::kProfile);
      apply_settings();
      unsaved_[static_cast<int>(Scope::kProfile)] = true;
      return answer(Error::kNone);
    case 25:
      return answer(Error::kNone);
    case 30:
      motion_.halt();
      return answer(Error::kNone);
    case 32:
      identified_ = true;
      return answer(Reply().text(protocol::kPrefix).comma().text(board_.model()).text(",FW").text(board_.firmware())
                        .comma().number(protocol::kVersion).comma().text(board_.serial()).comma().hex(kCapabilities));
    case 33:
      return answer(Reply().text(motion_.moving() ? "S,2," : "S,1,").number(static_cast<int>(sticky_)).comma().hex(flags()).comma()
                        .hex(faults()));
    case 34:
      if (*params == '\0') return answer(Reply().text("E,").number(static_cast<int>(sticky_)));
      return answer(clear_error(params));
    case 40:
      return housekeeping();
    case 46:
      return answer(Reply().text("R,").hex(board_.reset_flags()).comma().number(board_.last_marker())
                        .comma().number(board_.safe_mode() ? 1 : 0));
    case 50:
      return answer(Reply().text("N,").number(static_cast<int>(kSettingCount)).comma().number(kSettingsSchema));
    case 51:
      return get(params);
    case 52:
      return answer(set(params));
    case 53:
      return describe(params);
    case 54:
      return answer(begin_load(params));
    case 55: {
      const Error error = commit_load(params);
      if (error != Error::kNone) answer(error);  // else when it is stored
      return;
    }
    case 56:
      load_open_ = false;
      return answer(Error::kNone);
    case 57:
      return active_profile();
    case 58:
      return answer(Reply().text(refused_));
    case 60:
      return power_outputs();
    case 61:
      return answer(switch_output(params));
    case 62:
      return answer(clear_output(params));
    case 63:
      return input();
    case 64:
      return answer(guard_.release());
    case 65:
      return dew_channels();
    case 66:
      return answer(set_dew_channel(params));
    case 67:
      return answer(clear_dew_channel(params));
    case 70:
      return stepper_channel(params);
    case 71: case 72: case 74:
      return answer(move(number, params));
    case 73:
      return answer(halt_motor(params));
    case 76:
      return answer(clear_motors(params));
#ifdef UPBOX_COIL  // env g0b1_coil, for the bench (tools/README.md)
    case 78:
      return move_motor(params);
    // `n,0` coils off, `n,1` hold current, `n,2` run current for 10 s. `n`: GSTAT at the first look after a switch-off
    case 79: {
      if (params[0] >= '1' && params[0] <= '2' && params[1] == '\0') {
        Reply r;
        r.text("G,");
        if (const int flags = motors_.first_gstat(params[0] - '0'); flags >= 0) r.number(flags);
        return answer(r);
      }
      if (params[0] < '1' || params[0] > '2' || params[1] != ',' || params[2] < '0' || params[2] > '2' || params[3] != '\0') {
        return answer(Error::kBadParameter);
      }
      constexpr MotorDrivers::Coils kCoils[] = {MotorDrivers::Coils::kOff, MotorDrivers::Coils::kRest,
                                                MotorDrivers::Coils::kRun};
      if (motion_.moving()) return answer(Error::kBusy);
      return answer(motors_.drive(params[0] - '0', kCoils[params[2] - '0']));
    }
#endif
    case 80:
      return flat_panel();
    case 83:
      return answer(set_light(params));
    case 86:
      light_.clear();
      panel_.clear();
      return answer(Error::kNone);
    case 87:
      return *params == '\0' ? servo() : answer(test_servo(params));
    case 88:
      return fan();
    case 89:
      fan_.clear();
      return answer(Error::kNone);
    case 90:
      return ambient();
    default:
      return answer(Error::kUnknownCommand);
  }
}

protocol::Error Session::clear_error(const char* params) {
  if (std::strcmp(params, "0") != 0) return Error::kBadParameter;
  sticky_ = Error::kNone;
  return Error::kNone;
}

void Session::power_outputs() {
  const bool powered = outputs_powered(board_);
  Reply r;
  r.text("P,").number(PowerOutputs::kCount);
  for (int n = 1; n <= PowerOutputs::kCount; ++n) {
    r.comma().number(static_cast<int>(outputs_.state(n, powered))).comma();
    std::int32_t ma;
    if (outputs_.current_ma(n, powered, ma)) r.number(ma);
  }
  answer(r);
}

// `n,0/1[,F]`
protocol::Error Session::switch_output(const char* params) {
  const bool one_digit = params[0] >= '0' && params[0] <= '9' && params[1] == ',';
  if (!one_digit || (params[2] != '0' && params[2] != '1')) return Error::kBadParameter;
  const bool force = std::strcmp(params + 3, ",F") == 0;
  if (!force && params[3] != '\0') return Error::kBadParameter;
  return outputs_.set(params[0] - '0', params[2] == '1', force, outputs_powered(board_));
}

protocol::Error Session::clear_output(const char* params) {
  if (params[0] < '0' || params[0] > '9' || params[1] != '\0') return Error::kBadParameter;
  return outputs_.clear(params[0] - '0');
}

// `I,<state>,<mV>,<mA>,<last_trip>`. Safe mode knows only a latch: neither whether 12 V is there nor the last trip.
void Session::input() {
  Reply r;
  r.text("I,");
  if (!board_.safe_mode() || guard_.latched()) r.number(static_cast<int>(guard_.state(board_.power_good())));
  r.comma();
  std::int32_t mv, ma;
  if (input_.read(mv, ma)) {
    r.number(mv).comma().number(ma);
  } else {
    r.comma();
  }
  r.comma();
  if (guard_.last_trip(ma)) r.number(ma);
  answer(r);
}

// `D,<count>,{<state>,<mode>,<duty>,<mA>,<probe>}…,{<manual>}…`
void Session::dew_channels() {
  const bool powered = outputs_powered(board_);
  Reply r;
  r.text("D,").number(DewChannels::kCount);
  for (int n = 1; n <= DewChannels::kCount; ++n) {
    r.comma().number(static_cast<int>(dew_.state(n, powered))).comma().number(static_cast<int>(dew_.mode(n)));
    r.comma().number(dew_.duty(n, powered)).comma();
    std::int32_t ma;
    if (dew_.current_ma(n, powered, ma)) r.number(ma);
    r.comma();
    ProbeSample sample;
    std::int32_t tenths;
    if (probes_.probe(n, sample) && probe_temperature(sample, tenths)) r.number(tenths);
  }
  for (int n = 1; n <= DewChannels::kCount; ++n) r.comma().number(dew_.manual(n));
  answer(r);
}

// `n,<mode>[,<duty>]`
protocol::Error Session::set_dew_channel(const char* params) {
  if (params[0] < '0' || params[0] > '9' || params[1] != ',' || params[2] < '0' || params[2] > '2') {
    return Error::kBadParameter;
  }
  std::int32_t duty = DewChannels::kSameDuty;
  if (params[3] != '\0' && (params[3] != ',' || !protocol::parse_int(params + 4, duty) || duty < 0)) {
    return Error::kBadParameter;
  }
  return dew_.set(params[0] - '0', static_cast<DewChannels::Mode>(params[2] - '0'), duty, outputs_powered(board_));
}

protocol::Error Session::clear_dew_channel(const char* params) {
  if (params[0] < '0' || params[0] > '9' || params[1] != '\0') return Error::kBadParameter;
  return dew_.clear(params[0] - '0');
}

// `C,<cover>,<angle>,<light_set>,<light_actual>,<light_state>,<servo_mA>,<servo_temp>`. The cover is not driven yet.
void Session::flat_panel() {
  const LightOutput::Reading light = light_.read();
  answer(Reply().text("C,0,,").number(light.set).comma().number(light.actual).comma()
             .number(static_cast<int>(light.state)).text(",,"));
}

protocol::Error Session::set_light(const char* params) {
  std::int32_t current;
  if (!protocol::parse_int(params, current)) return Error::kBadParameter;
  return light_.set(current, outputs_powered(board_));
}

// `<pings>`
protocol::Error Session::test_servo(const char* params) {
  std::int32_t pings;
  if (!protocol::parse_int(params, pings)) return Error::kBadParameter;
  return panel_.test(pings, board_.power_good());
}

// `V,<state>,<sent>,<answered>,<status>`
void Session::servo() {
  const FlatPanel::Reading s = panel_.read();
  Reply r;
  r.text("V,").number(static_cast<int>(s.test)).comma().number(s.sent).comma().number(s.answered).comma();
  if (s.known) r.hex(s.status);
  answer(r);
}

// `A,<state>,<duty>,<rpm>`
void Session::fan() {
  const FanOutput::Reading f = fan_.read();
  Reply r;
  r.text("A,").number(static_cast<int>(f.state)).comma().number(f.duty).comma();
  if (f.measured) r.number(f.rpm);
  answer(r);
}

// `W,2,<t>,<rh>,<dew>`. Source 2 is a sensor outside the box. Safe mode does not switch it on, so it has none.
void Session::ambient() {
  AirReading air;
  if (!ambient_.read(air)) return answer(Error::kNoSensor);
  answer(Reply().text("W,2,").number(air.temperature).comma().number(air.humidity).comma().number(air.dew_point));
}

// Without a reading there is no warning.
bool Session::inside_air_hot() const {
  InsideAir air;
  return inside_air_.read(air) && air.temperature > settings_.value(Key::box_warn_temp);
}

bool Session::driver_hot() const { return motors_.read(1).prewarning || motors_.read(2).prewarning; }

// `n`: `M,<state>,<position>,<target>,<flags>`. The home switch is not read yet (#288).
void Session::stepper_channel(const char* params) {
  Motion::Reading m;
  const bool one_digit = params[0] >= '0' && params[0] <= '9' && params[1] == '\0';
  const Error error = one_digit ? motion_.read(params[0] - '0', m) : Error::kBadParameter;
  if (error != Error::kNone) return answer(error);
  Reply r;
  r.text("M,").number(m.state).comma().number(m.position).comma();
  if (m.state > 1) r.number(m.target);
  answer(r.comma().hex((m.trusted ? 0U : 1U << 0) | (m.current ? 1U << 2 : 0U)));
}

// `n,<position or steps>`
protocol::Error Session::move(int number, const char* params) {
  std::int32_t value;
  if (params[0] < '0' || params[0] > '9' || params[1] != ',' || !protocol::parse_int(params + 2, value)) {
    return Error::kBadParameter;
  }
  const int channel = params[0] - '0';
  if (number == 71) return motion_.move_to(channel, value);
  if (number == 72) return motion_.move_by(channel, value);
  return motion_.set_position(channel, value);
}

protocol::Error Session::halt_motor(const char* params) {
  if (params[0] < '0' || params[0] > '9' || params[1] != '\0') return Error::kBadParameter;
  return motion_.halt(params[0] - '0');
}

// `1` Base Unit, `2` Extension Module, which this firmware does not know yet.
protocol::Error Session::clear_motors(const char* params) {
  if ((params[0] != '1' && params[0] != '2') || params[1] != '\0') return Error::kBadParameter;
  if (params[0] == '2' || board_.safe_mode()) return Error::kNotAvailable;
  motors_.clear();
  return Error::kNone;
}

#ifdef UPBOX_COIL
// `n,<steps>`: a relative move, 0 halts. `n,p<pulses>`: pulses that are not counted, with the coils off. `n`:
// `T,<state>,<position>,<target>,<trusted>,<end>,<mscnt>,<late>`.
void Session::move_motor(const char* params) {
  const int n = params[0] - '0';
  if (n < 1 || n > Stepper::kCount) return answer(Error::kBadParameter);
  const Stepper::Reading m = stepper->read(n);
  if (params[1] == '\0') {
    Reply r;
    r.text("T,").number(static_cast<int>(m.state)).comma().number(m.position).comma().number(m.target).comma();
    r.number(m.trusted ? 1 : 0).comma().number(static_cast<int>(m.end)).comma();
    const MotorDrivers::Reading driver = motors_.read(n);
    if (driver.known) r.number(driver.position);
    return answer(r.comma().number(static_cast<std::int32_t>(stepper->late())));
  }
  std::int32_t steps;
  if (params[1] == ',' && params[2] == 'p') {
    return answer(protocol::parse_int(params + 3, steps) ? motors_.bench_pulses(n, steps) : Error::kBadParameter);
  }
  if (params[1] != ',' || !protocol::parse_int(params + 2, steps) || steps > Stepper::kFarthest || steps < -Stepper::kFarthest) {
    return answer(Error::kBadParameter);
  }
  if (steps == 0) {
    stepper->halt(n);
    return answer(Error::kNone);
  }
  // The heat allowance is not there yet (#351).
  const std::uint32_t distance = static_cast<std::uint32_t>(steps < 0 ? -steps : steps);
  const Key speed = n == 1 ? Key::mot_1_speed : Key::mot_2_speed, accel = n == 1 ? Key::mot_1_accel : Key::mot_2_accel;
  if (StepRamp::seconds(distance, settings_.value(speed), settings_.value(accel)) > 180) return answer(Error::kThermalLimit);
  answer(stepper->start(n, m.position + steps));
}
#endif

// `H,<mcu_temp>,<vdda>,,,<driver_temp>,<warnings>,<inside_temp>,<inside_rh>,<drv1>,<drv2>,<drv3>`. The third
// driver is on the Extension Module, which this firmware does not know yet.
void Session::housekeeping() {
  Reply r;
  std::int32_t value;
  r.text("H,");
  if (mcu_.temperature(value)) r.number(value);
  r.comma();
  if (mcu_.supply(value)) r.number(value);
  r.text(",,,");
  bool known = false, was_reset = false;
  std::int32_t hottest = 0;
  for (int channel = 1; channel <= MotorDrivers::kCount; ++channel) {
    const MotorDrivers::Reading driver = motors_.read(channel);
    known = known || driver.known;
    was_reset = was_reset || driver.was_reset;
    if (driver.temperature > hottest) hottest = driver.temperature;
  }
  if (known) r.number(hottest);
  r.comma().hex((driver_hot() ? 1U << 1 : 0U) | (was_reset ? 1U << 2 : 0U) | (board_.crystal_ok() ? 0U : 1U << 3) |
                (inside_air_hot() ? 1U << 4 : 0U)).comma();
  InsideAir air;
  if (inside_air_.read(air)) {
    r.number(air.temperature).comma().number(air.humidity);
  } else {
    r.comma();
  }
  for (int channel = 1; channel <= MotorDrivers::kCount; ++channel) {
    const MotorDrivers::Reading driver = motors_.read(channel);
    r.comma();
    if (driver.known) r.number(driver.temperature);
  }
  answer(r.comma());
}

void Session::get(const char* name) {
  Key key;
  if (!find_setting(name, key)) return answer(Error::kBadParameter);
  if (setting_def(key).type == Type::kText) return answer(Reply().text(settings_.text(key)));
  answer(Reply().number(settings_.value(key)));
}

protocol::Error Session::set(const char* params) {
  refused_ = "";
  const char* const comma = std::strchr(params, ',');
  if (comma == nullptr) return Error::kBadParameter;
  char name[protocol::kMaxCommand + 1];
  const std::size_t length = static_cast<std::size_t>(comma - params);
  std::memcpy(name, params, length);
  name[length] = '\0';
  const char* const text = comma + 1;

  Key key;
  if (!find_setting(name, key)) {
    if (load_open_) refused_ = std::strcpy(unknown_key_, name);
    return Error::kBadParameter;
  }
  const SettingDef& def = setting_def(key);
  refused_ = def.key;
  if (load_open_ && def.scope != Scope::kProfile) return Error::kBadParameter;
  if (!load_open_ && std::strncmp(def.key, "mot.", 4) == 0 && motion_.moving(def.key[4] - '0')) return Error::kBusy;
  Settings& target = load_open_ ? loading_ : settings_;
  if (def.type == Type::kText) {
    if (!target.set_text(key, text)) return Error::kBadParameter;
  } else {
    std::int32_t value;
    const std::int32_t before = target.value(key);
    if (!protocol::parse_int(text, value) || !target.set_value(key, value)) return Error::kBadParameter;
    const Key other = load_open_ ? Key::kCount : target.conflict_with(key);  // a load: all at once in `:55`
    if (other != Key::kCount) {
      target.set_value(key, before);
      refused_ = setting_def(other).key;
      return Error::kSettingConflict;
    }
    if (!load_open_ && value != before && axis_of(key) != 0) motion_.distrust_position(axis_of(key));
  }
  refused_ = "";
  if (!load_open_) {
    unsaved_[static_cast<int>(def.scope)] = true;
    apply_settings();
  }
  return Error::kNone;
}

// The light, the servo, the motors and the fan see a changed setting by themselves, but not one that the next command of the same packet
// changes back.
void Session::apply_settings() {
  if (settings_.value(Key::fp_fitted) == 0) light_.stop(), panel_.stop();
  motors_.settle();
  if (settings_.value(Key::fan_fitted) == 0) fan_.clear();
}

// `name,revision`
protocol::Error Session::begin_load(const char* params) {
  load_open_ = false;  // also when this one is refused: its settings must not go to the load before
  if (board_.safe_mode()) return Error::kNotAvailable;  // like `:23#`: the stored settings were not read
  if (motion_.moving()) return Error::kBusy;
  const char* const comma = std::strchr(params, ',');
  if (comma == nullptr) return Error::kBadParameter;
  const std::size_t length = static_cast<std::size_t>(comma - params);
  ProfileInfo info;
  if (length > kMaxProfileName) return Error::kBadParameter;
  std::memcpy(info.name, params, length);
  if (!valid_text(info.name, 1, kMaxProfileName) || !protocol::parse_int(comma + 1, info.revision) ||
      info.revision < 1) {
    return Error::kBadParameter;
  }
  loading_.reset(Scope::kProfile);
  loading_.profile = info;
  load_open_ = true;
  return Error::kNone;
}

protocol::Error Session::commit_load(const char* params) {
  refused_ = "";
  std::uint32_t crc;
  if (!parse_crc(params, crc)) return Error::kBadParameter;
  if (!load_open_) return Error::kProfileRefused;
  if (motion_.moving()) return Error::kBusy;
  if (crc != profile_crc(loading_)) return Error::kProfileRefused;
  const Key conflict = profile_conflict(loading_);
  if (conflict != Key::kCount) {
    refused_ = setting_def(conflict).key;
    return Error::kProfileRefused;
  }
  loading_.profile.crc = crc;
  store_.start_save_profile(loading_);
  saving_load_ = saving_ = answer_save_ = true;
  return Error::kNone;
}

void Session::active_profile() {
  const ProfileInfo& p = settings_.profile;
  Reply r;
  r.text("F,").text(p.name).comma();
  if (p.revision != 0) r.number(p.revision);
  r.comma().hex(profile_crc(settings_), 8).comma().number(profile_modified(settings_) ? 1 : 0);
  answer(r.comma().number(unsaved_[static_cast<int>(Scope::kProfile)] ? 0 : 1));
}

void Session::describe(const char* params) {
  std::int32_t i;
  if (!protocol::parse_int(params, i) || i < 0 || i >= static_cast<std::int32_t>(kSettingCount)) {
    return answer(Error::kBadParameter);
  }
  const SettingDef& d = setting_def(static_cast<Key>(i));
  Reply r;
  r.text(d.key).text(d.scope == Scope::kProfile ? ",P," : ",B,");
  r.text(d.type == Type::kText ? "t" : d.type == Type::kBool ? "b" : "i");
  r.comma().number(d.min).comma().number(d.max).comma();
  if (d.type != Type::kText) r.number(d.def);
  answer(r);
}

}  // namespace upbox

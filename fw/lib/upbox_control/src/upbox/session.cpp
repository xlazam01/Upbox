// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/session.h"

#include <cstring>

namespace upbox {

Reply& Reply::text(const char* s) {
  while (*s != '\0' && size_ < sizeof buffer_) buffer_[size_++] = *s++;
  return *this;
}

Reply& Reply::number(std::int32_t v) {
  char digits[12];
  std::size_t at = sizeof digits;
  digits[--at] = '\0';
  std::uint32_t u = v < 0 ? 0U - static_cast<std::uint32_t>(v) : static_cast<std::uint32_t>(v);
  do {
    digits[--at] = static_cast<char>('0' + u % 10);
    u /= 10;
  } while (u != 0);
  if (v < 0) digits[--at] = '-';
  return text(digits + at);
}

Reply& Reply::hex(std::uint32_t v) {
  char digits[9];
  std::size_t at = sizeof digits;
  digits[--at] = '\0';
  do {
    digits[--at] = "0123456789ABCDEF"[v & 0xF];
    v >>= 4;
  } while (v != 0);
  return text(digits + at);
}

void Session::port_opened() {
  parser_.reset();
  identified_ = false;
  answer_save_ = false;  // a save in progress completes, but its Host is gone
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
  if (!saving_) return;
  const SettingsStore::Result r = store_.poll(now_ms);
  if (r == SettingsStore::Result::kBusy) return;
  saving_ = false;
  const bool saved = r == SettingsStore::Result::kSaved;
  if (saved) {
    unsaved_ = false;
  } else {
    sticky_ = Error::kEeprom;
  }
  if (answer_save_) answer(saved ? Error::kNone : Error::kEeprom);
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
  if (store_.fault() || board_.safe_mode()) f |= 1U << 4;
  if (board_.safe_mode()) f |= 1U << 5;
  if (unsaved_) f |= 1U << 6;
  if (!board_.crystal_ok()) f |= 1U << 9;
  return f;
}

void Session::run(int number, const char* params) {
  if (!identified_ && number != 25 && number != 32) return answer(Error::kNotIdentified);

  // Commands without parameters refuse any, so a garbled one never acts.
  switch (number) {
    case 22: case 23: case 24: case 25: case 31: case 32: case 33: case 46: case 50: case 58:
    case 60:
      if (*params != '\0') return answer(Error::kBadParameter);
      break;
    default:
      break;
  }

  switch (number) {
    case 22:
    case 31:
      answer(Error::kNone);
      board_.restart(number == 22 ? Board::Restart::kFirmware : Board::Restart::kBootloader);
      return;
    case 23:
      if (board_.safe_mode()) return answer(Error::kNotAvailable);  // the stored settings were not read
      store_.start_save(settings_);
      saving_ = true;
      answer_save_ = true;
      return;
    case 24:
      settings_.reset(Scope::kProfile);
      unsaved_ = true;
      return answer(Error::kNone);
    case 25:
      return answer(Error::kNone);
    case 32:
      identified_ = true;
      return answer(Reply().text(protocol::kPrefix).comma().text(board_.model()).text(",FW").text(board_.firmware())
                        .comma().number(protocol::kVersion).comma().text(board_.serial()).comma().hex(0));
    case 33:
      return answer(Reply().text("S,1,").number(static_cast<int>(sticky_)).comma().hex(flags()).text(",0"));
    case 34:
      if (*params == '\0') return answer(Reply().text("E,").number(static_cast<int>(sticky_)));
      return answer(clear_error(params));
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
    case 58:
      return answer(Reply().text(refused_));
    case 60:
      return power_outputs();
    case 61:
      return answer(switch_output(params));
    default:
      return answer(Error::kUnknownCommand);
  }
}

protocol::Error Session::clear_error(const char* params) {
  if (std::strcmp(params, "0") != 0) return Error::kBadParameter;
  sticky_ = Error::kNone;
  return Error::kNone;
}

// Safe mode does not use the I2C bus, so it cannot tell whether 12 V is there. The outputs keep working (FW-05).
bool Session::outputs_powered() const { return board_.power_good() || board_.safe_mode(); }

void Session::power_outputs() {
  Reply r;
  r.text("P,").number(PowerOutputs::kCount);
  for (int n = 1; n <= PowerOutputs::kCount; ++n) {
    r.comma().number(static_cast<int>(outputs_.state(n, outputs_powered()))).comma();
    std::int32_t ma;
    if (outputs_.current_ma(n, outputs_powered(), ma)) r.number(ma);
  }
  answer(r);
}

// `n,0/1[,F]`
protocol::Error Session::switch_output(const char* params) {
  const bool one_digit = params[0] >= '0' && params[0] <= '9' && params[1] == ',';
  if (!one_digit || (params[2] != '0' && params[2] != '1')) return Error::kBadParameter;
  const bool force = std::strcmp(params + 3, ",F") == 0;
  if (!force && params[3] != '\0') return Error::kBadParameter;
  return outputs_.set(params[0] - '0', params[2] == '1', force, outputs_powered());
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
  if (!find_setting(name, key)) return Error::kBadParameter;
  const SettingDef& def = setting_def(key);
  refused_ = def.key;
  if (def.type == Type::kText) {
    if (!settings_.set_text(key, text)) return Error::kBadParameter;
  } else {
    std::int32_t value;
    const std::int32_t before = settings_.value(key);
    if (!protocol::parse_int(text, value) || !settings_.set_value(key, value)) return Error::kBadParameter;
    const Key other = settings_.conflict_with(key);
    if (other != Key::kCount) {
      settings_.set_value(key, before);
      refused_ = setting_def(other).key;
      return Error::kSettingConflict;
    }
  }
  refused_ = "";
  unsaved_ = true;
  return Error::kNone;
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

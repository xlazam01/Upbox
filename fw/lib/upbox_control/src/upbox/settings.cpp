// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/settings.h"

#include <cstring>

namespace upbox {

namespace {

constexpr SettingDef kTable[] = {
#define UPBOX_SETTING(id, key, number, scope, type, min, max, def) \
  {key, number, Scope::scope, Type::type, min, max, def},
#include "upbox/settings_table.inc"
#undef UPBOX_SETTING
};

// `low` must not be above `high`; with strict, not equal either.
struct OrderRule {
  Key low;
  Key high;
  bool strict;
};
constexpr OrderRule kOrderRules[] = {
    {Key::mot_1_hold_ma, Key::mot_1_run_ma, false}, {Key::mot_2_hold_ma, Key::mot_2_run_ma, false},
    {Key::mot_3_hold_ma, Key::mot_3_run_ma, false}, {Key::mot_1_home_pos, Key::mot_1_max, false},
    {Key::mot_2_home_pos, Key::mot_2_max, false},   {Key::mot_3_home_pos, Key::mot_3_max, false},
    {Key::in_warn_ma, Key::in_trip_ma, false},      {Key::fan_start, Key::fan_full, true},
};

bool valid_value(Key key, std::int32_t v) {
  const SettingDef& d = setting_def(key);
  if (v < d.min || v > d.max) return false;
  if (key == Key::mot_1_usteps || key == Key::mot_2_usteps || key == Key::mot_3_usteps) return (v & (v - 1)) == 0;
  return true;
}

}  // namespace

const SettingDef& setting_def(Key key) { return kTable[static_cast<std::size_t>(key)]; }

bool find_setting(const char* key, Key& out) {
  for (std::size_t i = 0; i < kSettingCount; ++i) {
    if (std::strcmp(kTable[i].key, key) == 0) {
      out = static_cast<Key>(i);
      return true;
    }
  }
  return false;
}

bool find_setting(std::uint16_t number, Key& out) {
  for (std::size_t i = 0; i < kSettingCount; ++i) {
    if (kTable[i].number == number) {
      out = static_cast<Key>(i);
      return true;
    }
  }
  return false;
}

bool valid_text(const char* text, std::size_t min, std::size_t max) {
  const std::size_t length = std::strlen(text);
  if (length < min || length > max) return false;
  for (const char* c = text; *c != '\0'; ++c) {
    if (*c < 0x20 || *c > 0x7E || std::strchr(",#:|", *c) != nullptr) return false;
  }
  return true;
}

Settings::Settings() {
  std::int32_t slot = 0;
  for (std::size_t i = 0; i < kSettingCount; ++i) {
    if (kTable[i].type == Type::kText) values_[i] = slot++;
  }
  reset(Scope::kProfile);
  reset(Scope::kBox);
}

void Settings::reset(Scope scope) {
  for (std::size_t i = 0; i < kSettingCount; ++i) {
    if (kTable[i].scope != scope) continue;
    if (kTable[i].type == Type::kText) {
      texts_[values_[i]][0] = '\0';
    } else {
      values_[i] = kTable[i].def;
    }
  }
}

void Settings::take_profile(const Settings& from) {
  for (std::size_t i = 0; i < kSettingCount; ++i) {
    if (kTable[i].scope != Scope::kProfile) continue;
    if (kTable[i].type == Type::kText) {
      std::memcpy(texts_[values_[i]], from.texts_[from.values_[i]], sizeof texts_[0]);
    } else {
      values_[i] = from.values_[i];
    }
  }
  profile = from.profile;
}

const char* Settings::text(Key key) const {
  return setting_def(key).type == Type::kText ? texts_[values_[index(key)]] : "";
}

bool Settings::set_value(Key key, std::int32_t value) {
  if (setting_def(key).type == Type::kText || !valid_value(key, value)) return false;
  values_[index(key)] = value;
  return true;
}

bool Settings::set_text(Key key, const char* text) {
  const SettingDef& d = setting_def(key);
  if (d.type != Type::kText) return false;
  if (!valid_text(text, static_cast<std::size_t>(d.min), static_cast<std::size_t>(d.max))) return false;
  std::memcpy(texts_[values_[index(key)]], text, std::strlen(text) + 1);
  return true;
}

Key Settings::conflict_with(Key key) const {
  for (const OrderRule& r : kOrderRules) {
    if (key != r.low && key != r.high) continue;
    const std::int32_t low = value(r.low), high = value(r.high);
    if (low > high || (r.strict && low == high)) return key == r.low ? r.high : r.low;
  }
  // One rotator at most: channel 2 cannot take the role while channel 3 is in use (FW-39).
  if (key == Key::mot_2_role || key == Key::mot_3_fitted) {
    if (value(Key::mot_2_role) == 1 && value(Key::mot_3_fitted) == 1) {
      return key == Key::mot_2_role ? Key::mot_3_fitted : Key::mot_2_role;
    }
  }
  return Key::kCount;
}

}  // namespace upbox

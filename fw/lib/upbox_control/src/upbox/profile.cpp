// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/profile.h"

#include "upbox/reply.h"
#include "upbox/settings_store.h"

namespace upbox {

std::uint32_t profile_crc(const Settings& settings) {
  std::uint32_t crc = 0;
  for (std::size_t i = 0; i < kSettingCount; ++i) {
    const Key key = static_cast<Key>(i);
    const SettingDef& d = setting_def(key);
    if (d.scope != Scope::kProfile) continue;
    Reply line;
    line.text(d.key).text("=");
    if (d.type == Type::kText) {
      line.text(settings.text(key));
    } else {
      line.number(settings.value(key));
    }
    line.text("\n");
    crc = crc32(reinterpret_cast<const std::uint8_t*>(line.data()), line.size(), crc);
  }
  return crc;
}

bool profile_modified(const Settings& settings) {
  return settings.profile.revision != 0 && settings.profile.crc != profile_crc(settings);
}

Key profile_conflict(const Settings& settings) {
  for (std::size_t i = 0; i < kSettingCount; ++i) {
    const Key key = static_cast<Key>(i);
    if (setting_def(key).scope == Scope::kProfile && settings.conflict_with(key) != Key::kCount) return key;
  }
  return Key::kCount;
}

int axis_of(Key key) {
  constexpr Key kAxis[][3] = {
      {Key::mot_1_usteps, Key::mot_2_usteps, Key::mot_3_usteps},
      {Key::mot_1_step_size, Key::mot_2_step_size, Key::mot_3_step_size},
      {Key::mot_1_reverse, Key::mot_2_reverse, Key::mot_3_reverse},
      {Key::mot_1_max, Key::mot_2_max, Key::mot_3_max},
      {Key::mot_1_home, Key::mot_2_home, Key::mot_3_home},
      {Key::mot_1_home_dir, Key::mot_2_home_dir, Key::mot_3_home_dir},
      {Key::mot_1_home_pos, Key::mot_2_home_pos, Key::mot_3_home_pos},
      {Key::mot_1_fitted, Key::mot_2_fitted, Key::mot_3_fitted},
      {Key::kCount, Key::mot_2_cdeg_per_rev, Key::mot_3_cdeg_per_rev},
      {Key::kCount, Key::mot_2_steps_per_rev, Key::mot_3_steps_per_rev},
      {Key::kCount, Key::mot_2_role, Key::kCount},
  };
  for (const auto& same : kAxis) {
    for (int i = 0; i < 3; ++i) {
      if (key == same[i]) return i + 1;
    }
  }
  return 0;
}

bool axis_changed(const Settings& a, const Settings& b, int channel) {
  for (std::size_t i = 0; i < kSettingCount; ++i) {
    const Key key = static_cast<Key>(i);
    if (axis_of(key) == channel && a.value(key) != b.value(key)) return true;
  }
  return false;
}

std::uint32_t axis_crc(const Settings& settings, int channel) {
  std::uint32_t crc = 0;
  for (std::size_t i = 0; i < kSettingCount; ++i) {
    const Key key = static_cast<Key>(i);
    const SettingDef& d = setting_def(key);
    const auto value = static_cast<std::uint32_t>(settings.value(key));
    if (axis_of(key) != channel || settings.value(key) == d.def) continue;
    std::uint8_t entry[6] = {static_cast<std::uint8_t>(d.number), static_cast<std::uint8_t>(d.number >> 8)};
    for (int b = 0; b < 4; ++b) entry[2 + b] = static_cast<std::uint8_t>(value >> (8 * b));
    crc = crc32(entry, sizeof entry, crc);
  }
  return crc;
}

}  // namespace upbox

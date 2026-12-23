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

bool axis_changed(const Settings& a, const Settings& b, int channel) {
  constexpr Key kNone = Key::kCount;
  constexpr Key kAxis[3][10] = {
      {Key::mot_1_usteps, Key::mot_1_step_size, Key::mot_1_reverse, Key::mot_1_max, Key::mot_1_home,
       Key::mot_1_home_dir, Key::mot_1_home_pos, kNone, kNone, kNone},
      {Key::mot_2_usteps, Key::mot_2_step_size, Key::mot_2_reverse, Key::mot_2_max, Key::mot_2_home,
       Key::mot_2_home_dir, Key::mot_2_home_pos, Key::mot_2_cdeg_per_rev, Key::mot_2_steps_per_rev, Key::mot_2_role},
      {Key::mot_3_usteps, Key::mot_3_step_size, Key::mot_3_reverse, Key::mot_3_max, Key::mot_3_home,
       Key::mot_3_home_dir, Key::mot_3_home_pos, Key::mot_3_cdeg_per_rev, Key::mot_3_steps_per_rev, kNone},
  };
  for (Key key : kAxis[channel - 1]) {
    if (key != kNone && a.value(key) != b.value(key)) return true;
  }
  return false;
}

}  // namespace upbox

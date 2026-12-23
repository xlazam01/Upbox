// SPDX-License-Identifier: GPL-3.0-or-later
// The settings of the box: one table (FW-50) and the running values. docs/PROFILES.md.
#pragma once

#include <cstddef>
#include <cstdint>

namespace upbox {

enum class Scope : std::uint8_t { kProfile, kBox };
enum class Type : std::uint8_t { kInt, kBool, kText };

inline constexpr std::size_t kMaxText = 15;
inline constexpr std::size_t kMaxProfileName = 24;
inline constexpr int kSettingsSchema = 1;

struct SettingDef {
  const char* key;
  std::uint16_t number;  // identity in the EEPROM, never reused
  Scope scope;
  Type type;
  std::int32_t min;  // for text: length
  std::int32_t max;
  std::int32_t def;  // text defaults are empty
};

// Index into the table, in ascending key order.
enum class Key : std::uint16_t {
#define UPBOX_SETTING(id, key, number, scope, type, min, max, def) id,
#include "upbox/settings_table.inc"
#undef UPBOX_SETTING
  kCount
};
inline constexpr std::size_t kSettingCount = static_cast<std::size_t>(Key::kCount);

inline constexpr std::size_t kTextCount = 0
#define UPBOX_SETTING(id, key, number, scope, type, min, max, def) +(Type::type == Type::kText ? 1 : 0)
#include "upbox/settings_table.inc"
#undef UPBOX_SETTING
    ;

const SettingDef& setting_def(Key key);
bool find_setting(const char* key, Key& out);
bool find_setting(std::uint16_t number, Key& out);

// Printable ASCII without `,` `#` `:` `|` (PROTOCOL section 2), and a length in range.
bool valid_text(const char* text, std::size_t min, std::size_t max);

// The Rig Profile that was loaded last. Its settings may have been changed since.
struct ProfileInfo {
  char name[kMaxProfileName + 1] = "";
  std::int32_t revision = 0;  // 0: none was loaded
  std::uint32_t crc = 0;      // of the settings as loaded
};

class Settings {
 public:
  Settings();

  ProfileInfo profile;

  std::int32_t value(Key key) const { return values_[index(key)]; }  // integers and booleans
  const char* text(Key key) const;                                   // text settings

  // Checks type and range only. False leaves the value as it was.
  bool set_value(Key key, std::int32_t value);
  bool set_text(Key key, const char* text);

  void reset(Scope scope);

  // The Rig Profile settings and `profile` of `from`. Box Settings stay.
  void take_profile(const Settings& from);

  // A setting that contradicts `key` (home beyond the travel, warning above the trip...), or kCount.
  Key conflict_with(Key key) const;

 private:
  static constexpr std::size_t index(Key key) { return static_cast<std::size_t>(key); }
  std::int32_t values_[kSettingCount];  // for text: its slot in texts_
  char texts_[kTextCount][kMaxText + 1];
};

}  // namespace upbox

// SPDX-License-Identifier: GPL-3.0-or-later
// The rules of a Rig Profile as a whole (FW-51 to FW-56). docs/PROFILES.md.
#pragma once

#include <cstdint>

#include "upbox/settings.h"

namespace upbox {

// CRC-32 over `key=value` plus LF for every Rig Profile setting, in key order (PROFILES section 2).
// Test vector: sw/protocol/testdata.
std::uint32_t profile_crc(const Settings& settings);

// The Rig Profile settings differ from the profile that was loaded. False when none was loaded.
bool profile_modified(const Settings& settings);

// The first Rig Profile setting that contradicts another one, or kCount.
Key profile_conflict(const Settings& settings);

// The Stepper Channel whose position is not trusted after a change of this setting, or 0: role, scaling, direction, travel,
// home settings and `fitted` (FW-54).
int axis_of(Key key);
// One of these differs.
bool axis_changed(const Settings& a, const Settings& b, int channel);
// The same for as long as none of these differs. Over those that are not at their default, so that a setting that newer
// firmware adds does not change it.
std::uint32_t axis_crc(const Settings& settings, int channel);

}  // namespace upbox

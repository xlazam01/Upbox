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

// The role, scaling, direction, travel or home settings of a Stepper Channel differ (FW-54).
bool axis_changed(const Settings& a, const Settings& b, int channel);

}  // namespace upbox

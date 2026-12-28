// SPDX-License-Identifier: GPL-3.0-or-later
// The eFuse of the Flat Panel Port. The light and the servo hang on it (ADR 0013), so it is on while one of them wants it.
#pragma once

#include "drivers/expander.h"

namespace upbox::panel_supply {

inline bool for_light = false, for_servo = false;

// Before an expander::write_levels().
inline void set() { expander::set(pins::expander_base::kServoEfuseEn, for_light || for_servo); }

}  // namespace upbox::panel_supply

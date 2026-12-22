// SPDX-License-Identifier: GPL-3.0-or-later
#pragma once

namespace upbox::clock {

// 64 MHz core and 48 MHz USB from the 8 MHz crystal. Without it the core runs from the internal oscillator,
// and USB works on the G0B1 only, which has the 48 MHz one (FW-06).
void start();
bool crystal_ok();

}  // namespace upbox::clock

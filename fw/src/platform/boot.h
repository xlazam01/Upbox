// SPDX-License-Identifier: GPL-3.0-or-later
// Start-up before the clocks, resets, the watchdog and what survives them (FW-01, FW-04, FW-05, FW-07).
#pragma once

#include <cstdint>

namespace upbox::boot {

// Where the firmware was when it stopped: `last_marker` of `:46#` (docs/PROTOCOL.md).
enum class Marker : std::uint8_t { kStart = 1, kClock, kStorage, kUsb, kLoopUsb, kLoopSession, kIdle };

// First call in main(). Resets once more after an update, and enters the ROM bootloader if the last run asked for it.
void enter_bootloader_if_requested();
// Second call: pins to their safe levels, Power Outputs as before the reset, watchdog running.
void safe_start();

void mark(Marker marker);
void feed_watchdog();  // called in the main loop only

std::uint8_t reset_flags();  // RCC_CSR >> 24 at start-up
std::uint8_t last_marker();  // of the run before
bool safe_mode();            // the watchdog ended the run before
bool safe_mode_failed();     // and that run was in safe mode too: use no I2C at all

// Power Outputs 1 to 3, bit 0 = 1.
void set_outputs(std::uint8_t on);
// Kept through a reset, not through a power-on (FW-03). safe_start() switches on the outputs in the low three bits.
void remember_outputs(std::uint16_t state);
bool outputs_before_reset(std::uint16_t& state);  // false after a power-on

// The input stage: true switches it off. safe_start() switches it off again when it was latched before the reset.
void switch_input_off(bool off);
void remember_input_latch(bool latched);  // kept through a reset, not through a power-on
bool input_latched_before_reset();        // false after a power-on

// Dew Channels 1 and 2, bit 0 = 1. safe_start() leaves them off.
void set_dew(std::uint8_t on);
void remember_dew(std::uint32_t state);  // 22 bits
bool dew_before_reset(std::uint32_t& state);  // false after a power-on; 0 if no state was kept
void remember_dew_cut(std::uint8_t cut);      // the reduction of their duties, up to 199, beside the input latch
std::uint8_t dew_cut_before_reset();          // 0 after a power-on, and if none was kept

[[noreturn]] void restart(bool into_bootloader);

}  // namespace upbox::boot

// SPDX-License-Identifier: GPL-3.0-or-later
// The dew heating gives way before the input latches (FW-14): when the input draws more than `in.warn_ma`, it lowers the
// limit of both duties together, and lets it rise again slowly. It only ever touches that limit. The latch does not wait
// for it: InputGuard counts its 2 s as if nothing was here.
#pragma once

#include <cstdint>

#include "upbox/dew_channels.h"
#include "upbox/input_guard.h"
#include "upbox/settings.h"

namespace upbox {

class DewReducer {
 public:
  DewReducer(DewChannels& channels, const InputGuard& guard, const Settings& settings)
      : channels_(channels), guard_(guard), settings_(settings) {}

  // After each InputGuard::poll(). All times count only while the current is measured, so without a measurement, without
  // 12 V, with a latched input and in safe mode the limit stays as it is.
  void poll();

 private:
  static constexpr std::int32_t kGapMa = 200;         // below `in.warn_ma`: where a cut goes, and the return ends
  static constexpr std::uint32_t kUrgentMs = 600;     // above `in.trip_ma`: then to the least at once
  static constexpr std::uint32_t kReturnMs = 10000;   // after the last cut
  static constexpr std::uint32_t kStepMs = 1000;      // for 1 %

  void cut(int limit);

  DewChannels& channels_;
  const InputGuard& guard_;
  const Settings& settings_;
  std::uint32_t above_ms_ = 0;            // the mean above the warning
  std::uint32_t settle_ms_ = 0;           // until the mean shows nothing from before the last cut
  std::uint32_t since_cut_ms_ = 0;        // up to kReturnMs
  std::uint32_t room_ms_ = 0;             // the mean below the level of the return, up to kStepMs
};

}  // namespace upbox

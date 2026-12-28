// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/dew_reducer.h"

#include <algorithm>

namespace upbox {

void DewReducer::poll() {
  InputGuard::Mean mean;
  if (!guard_.mean(mean)) return;
  since_cut_ms_ = std::min(since_cut_ms_ + mean.step_ms, kReturnMs);
  settle_ms_ -= std::min(settle_ms_, mean.step_ms);

  const DewChannels::Heat heat = channels_.heat();
  if (mean.over_ms >= kUrgentMs && heat.duty > heat.least) return cut(heat.least);

  // The current of a channel that waits is not in the mean yet, so the mean says nothing about cuts or room.
  if (heat.waits) {
    above_ms_ = room_ms_ = 0;
    return;
  }

  const std::int32_t warn = settings_.value(Key::in_warn_ma);  // at least 1000
  if (mean.ma > warn) {
    room_ms_ = 0;
    if (settle_ms_ > 0 || heat.duty <= heat.least) {
      above_ms_ = 0;
      return;
    }
    above_ms_ += mean.step_ms;
    if (above_ms_ < mean.window_ms) return;  // a load that has just come is not in the whole mean yet
    // The duty at which the straps draw so much less. Of a strap whose current is not known nothing is expected, so the
    // cut is too large rather than too small. At most 200 * 7.9e6 (two times 39.1 A at 100 %) = 1.6e9.
    const std::int32_t excess = (mean.ma - warn + kGapMa) * 100;  // at most 4e6
    const std::int32_t left = std::max<std::int32_t>(heat.ma_percent - excess, 0);
    return cut(left == 0 ? heat.least : heat.duty * left / heat.ma_percent);
  }
  above_ms_ = 0;
  if (mean.ma >= warn - kGapMa) {
    room_ms_ = 0;
    return;
  }
  room_ms_ = std::min(room_ms_ + mean.step_ms, kStepMs);
  if (room_ms_ < kStepMs || since_cut_ms_ < kReturnMs) return;
  room_ms_ = 0;
  channels_.limit_total(channels_.total_limit() + 1);
}

void DewReducer::cut(int limit) {
  channels_.limit_total(limit);
  InputGuard::Mean mean;
  settle_ms_ = guard_.mean(mean) ? mean.window_ms : 0;
  above_ms_ = room_ms_ = since_cut_ms_ = 0;
}

}  // namespace upbox

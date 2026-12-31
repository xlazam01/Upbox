// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/home_switch.h"

namespace upbox {

void HomeSwitch::tick(std::int32_t home, bool high, std::int32_t count) {
  const bool active = home == 1 ? !high : home == 2 && high;
  if (active == active_) {
    reads_ = 0;
    return;
  }
  if (reads_ == 0) first_ = count;
  if (++reads_ < kReads) return;
  reads_ = 0;
  changed_at_ = first_;
  active_ = active;
}

}  // namespace upbox

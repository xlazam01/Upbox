// SPDX-License-Identifier: GPL-3.0-or-later
// The home switch of one Stepper Channel: its filter, and where the motor was when the switch changed (FW-36; #288).
#pragma once

#include <cstdint>

namespace upbox {

// The HOME pins. A switch connects its pin to ground, so an open one, or a cable that is off, reads high.
class HomeSwitchPort {
 public:
  virtual bool high(int channel) const = 0;  // Stepper Channel 1 or 2. Also called in the tick.

 protected:
  ~HomeSwitchPort() = default;
};

class HomeSwitch {
 public:
  static constexpr int kReads = 5;  // equal ones in a row count as a change (bounce under 5 ms: assumed, not measured)

  // Every millisecond, in the tick. `home` is `mot.n.home`: 0 no switch, 1 closes at home, 2 opens at home. `count` is the
  // position of the motor now, with the steps of the move that runs.
  void tick(std::int32_t home, bool high, std::int32_t count);

  bool active() const { return active_; }
  // The position at the first of the reads that made the last change. So neither the filter nor a slow main loop moves it.
  std::int32_t changed_at() const { return changed_at_; }

 private:
  // The tick writes them, the main loop reads them.
  volatile bool active_ = false;
  volatile std::int32_t changed_at_ = 0;
  std::int32_t first_ = 0;
  int reads_ = 0;  // in a row that differ from active_
};

}  // namespace upbox

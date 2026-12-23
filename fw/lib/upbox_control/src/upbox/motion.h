// SPDX-License-Identifier: GPL-3.0-or-later
// What a profile load needs from the motors and the cover (FW-53, FW-54).
#pragma once

namespace upbox {

class Motion {
 public:
  virtual bool moving() const = 0;                  // a motor or the cover
  virtual void distrust_position(int channel) = 0;  // Stepper Channel 1 to 3: needs homing or a sync

 protected:
  ~Motion() = default;
};

// Until the firmware drives motors and the cover.
class NoMotion final : public Motion {
 public:
  bool moving() const override { return false; }
  void distrust_position(int) override {}
};

}  // namespace upbox

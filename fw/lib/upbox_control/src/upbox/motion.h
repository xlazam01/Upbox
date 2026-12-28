// SPDX-License-Identifier: GPL-3.0-or-later
// What the session needs from the motors and the cover while they move (FW-53, FW-54).
#pragma once

namespace upbox {

class Motion {
 public:
  virtual bool moving() const = 0;                  // a motor or the cover
  virtual bool moving(int channel) const = 0;       // Stepper Channel 1 to 3
  virtual void distrust_position(int channel) = 0;  // Stepper Channel 1 to 3: needs homing or a sync
  virtual bool take_timeout() = 0;                  // true once after a move that could not start in time

 protected:
  ~Motion() = default;
};

}  // namespace upbox

// SPDX-License-Identifier: GPL-3.0-or-later
// What the session needs from the motors and the cover while they move (FW-32, FW-35, FW-53, FW-54).
#pragma once

#include <cstdint>

#include "upbox/frame.h"

namespace upbox {

class Motion {
 public:
  struct Reading {
    int state;  // of `:70`: 0 not available, 1 idle, 2 moving, 3 homing, 4 halting
    std::int32_t position, target;
    bool trusted;
    bool current;  // in the coils of this motor
    bool at_switch;  // its home switch is active
  };

  virtual bool moving() const = 0;                  // a motor or the cover
  virtual bool moving(int channel) const = 0;       // Stepper Channel 1 to 3
  virtual void distrust_position(int channel) = 0;  // Stepper Channel 1 to 3: needs homing or a sync
  virtual bool take_timeout() = 0;                  // true once after a move that could not start in time
  virtual bool take_no_home() = 0;                  // true once after a home switch that was not found
  virtual bool settled() const = 0;                 // every position is stored, or cannot be
  virtual bool take_store_failure() = 0;            // true once after one could not be

  // `:70` to `:75` for any number of a Stepper Channel, and `:30`.
  virtual protocol::Error read(int channel, Reading& reading) const = 0;
  virtual protocol::Error move_to(int channel, std::int32_t position) = 0;
  virtual protocol::Error move_by(int channel, std::int32_t steps) = 0;
  virtual protocol::Error halt(int channel) = 0;
  virtual void halt() = 0;  // everything
  virtual protocol::Error set_position(int channel, std::int32_t position) = 0;
  virtual protocol::Error home(int channel) = 0;

 protected:
  ~Motion() = default;
};

}  // namespace upbox

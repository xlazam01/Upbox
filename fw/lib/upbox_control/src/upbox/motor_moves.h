// SPDX-License-Identifier: GPL-3.0-or-later
// The move commands: which moves the box accepts, inside which travel, and what it answers (FW-32, FW-33, FW-35, FW-36; #348, #288).
#pragma once

#include <cstdint>

#include "upbox/frame.h"
#include "upbox/motion.h"
#include "upbox/motor_drivers.h"
#include "upbox/settings.h"
#include "upbox/stepper.h"

namespace upbox {

class MotorMoves final : public Motion {
 public:
  MotorMoves(Stepper& stepper, PositionStore& store, const MotorDrivers& drivers, const Settings& settings)
      : stepper_(stepper), store_(store), drivers_(drivers), settings_(settings) {}

  bool moving() const override { return stepper_.moving(); }
  bool moving(int channel) const override { return stepper_.moving(channel); }
  void distrust_position(int channel) override { stepper_.distrust_position(channel); }
  bool take_timeout() override { return stepper_.take_timeout(); }
  bool take_no_home() override { return stepper_.take_no_home(); }
  bool settled() const override { return stepper_.settled(); }
  bool take_store_failure() override { return store_.failed(); }

  protocol::Error read(int channel, Reading& reading) const override;
  protocol::Error move_to(int channel, std::int32_t position) override;
  protocol::Error move_by(int channel, std::int32_t steps) override;
  protocol::Error halt(int channel) override;
  void halt() override { stepper_.halt(); }
  protocol::Error set_position(int channel, std::int32_t position) override;
  protocol::Error home(int channel) override;

 private:
  static protocol::Error known(int channel);
  std::int32_t travel(int channel) const;
  protocol::Error start(int channel, std::int32_t target);

  Stepper& stepper_;
  PositionStore& store_;
  const MotorDrivers& drivers_;
  const Settings& settings_;
};

}  // namespace upbox

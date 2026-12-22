// SPDX-License-Identifier: GPL-3.0-or-later
// The IN pins of the three BTS7008 behind the Power Outputs. boot keeps their state through a reset.
#pragma once

#include "platform/boot.h"
#include "upbox/power_outputs.h"

namespace upbox {

class PowerOutputPins final : public PowerOutputPort {
 public:
  void write(std::uint8_t on) override { boot::set_outputs(on); }
  bool remembered(std::uint8_t& on) const override { return boot::outputs_before_reset(on); }
};

}  // namespace upbox

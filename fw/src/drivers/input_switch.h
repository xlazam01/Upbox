// SPDX-License-Identifier: GPL-3.0-or-later
// PD0, HSWAP_UVLO_LATCH: high pulls the UVLO pin of the LM5069 down, which switches the 12 V input off (IP-08).
#pragma once

#include "platform/boot.h"
#include "upbox/input_guard.h"

namespace upbox {

class InputSwitchPin final : public InputSwitchPort {
 public:
  void switch_off(bool off) override { boot::switch_input_off(off); }
  void remember(bool latched) override { boot::remember_input_latch(latched); }
  bool remembered() const override { return boot::input_latched_before_reset(); }
};

}  // namespace upbox

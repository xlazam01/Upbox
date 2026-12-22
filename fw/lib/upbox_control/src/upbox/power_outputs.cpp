// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/power_outputs.h"

namespace upbox {

namespace {
constexpr Key kProtect[PowerOutputs::kCount] = {Key::po_1_protect, Key::po_2_protect, Key::po_3_protect};
}  // namespace

void PowerOutputs::start() {
  if (!port_.remembered(on_)) {
    on_ = bit(1);  // the Host Output has no `boot` setting: it is always on
    if (settings_.value(Key::po_2_boot) != 0) on_ |= bit(2);
    if (settings_.value(Key::po_3_boot) != 0) on_ |= bit(3);
  }
  port_.write(on_);
}

PowerOutputs::State PowerOutputs::state(int output, bool powered) const {
  if (!powered) return State::kNotAvailable;
  return (on_ & bit(output)) != 0 ? State::kOn : State::kOff;
}

protocol::Error PowerOutputs::set(int output, bool on, bool force, bool powered) {
  if (output < 1 || output > kCount + 1) return protocol::Error::kBadParameter;
  if (output > kCount || !powered) return protocol::Error::kNotAvailable;
  if (on) {
    on_ |= bit(output);
  } else {
    if (!force && settings_.value(kProtect[output - 1]) != 0) return protocol::Error::kProtected;
    on_ &= static_cast<std::uint8_t>(~bit(output));
  }
  port_.write(on_);
  return protocol::Error::kNone;
}

}  // namespace upbox

// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/control.h"

namespace upbox {

void Control::start() {
  if (!board_.safe_mode()) store_.load(settings_);
  guard_.start(board_.safe_mode());
  outputs_.start();
  dew_.start(board_.safe_mode());
  light_.start(board_.safe_mode());
  panel_.start(board_.safe_mode());
  motors_.start(board_.safe_mode());
  if (!board_.safe_mode()) stepper_.restore();
  fan_.start(board_.safe_mode());
}

void Control::poll(std::uint32_t now_ms, bool bus_free) {
  // An answer always fits the send buffer, because the next command waits for room.
  while (true) {
    if (host_.session_begun()) session_.port_opened();
    if (!bus_free || !session_.ready() || host_.room() < sizeof(Reply)) break;
    const int byte = host_.read();
    if (byte < 0) break;
    session_.feed(static_cast<std::uint8_t>(byte));
  }
  if (!host_.connected()) session_.host_gone();
  session_.poll(now_ms);
  regulate(now_ms);
}

}  // namespace upbox

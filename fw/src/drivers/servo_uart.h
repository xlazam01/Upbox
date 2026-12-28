// SPDX-License-Identifier: GPL-3.0-or-later
// The servo bus: USART3 on PB8 in half duplex, and SERVO_DE, which switches the bus driver on (FP-14).
#pragma once

#include "upbox/servo_bus.h"

namespace upbox {

class ServoUart final : public ServoPort {
 public:
  void send(const std::uint8_t* packet, std::size_t size) override;
  int receive() override;

 private:
  void start();
  bool started_ = false;
  std::size_t next_ = 0;  // to read from the ring
};

}  // namespace upbox

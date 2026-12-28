// SPDX-License-Identifier: GPL-3.0-or-later
// The wire to both motor drivers, USART2 on PD5 in half duplex, and ENN on PC12.
#pragma once

#include "upbox/tmc2209.h"

namespace upbox {

class TmcUart final : public MotorPort {
 public:
  void send(const std::uint8_t* bytes, std::size_t size) override;
  int receive() override;
  void enable(bool on) override;

 private:
  void start();
  bool started_ = false;
  std::size_t next_ = 0;  // to read from the ring
};

}  // namespace upbox

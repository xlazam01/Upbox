// SPDX-License-Identifier: GPL-3.0-or-later
// The port of the box with faults on its answers. The commands always arrive and run.
#pragma once

#include <chrono>
#include <cstddef>
#include <deque>
#include <string>

#include "tcp_port.h"
#include "upbox/control.h"

namespace sim {

class LinkFaults final : public upbox::HostPort {
 public:
  explicit LinkFaults(TcpPort& port) : port_(port) {}

  bool silent = false;   // no answers
  bool garbage = false;  // answers that are not ASCII, each still with its `#`
  bool nohash = false;   // answers without their `#`
  std::chrono::milliseconds delay{0};  // real time, whatever the time factor

  // `text` is one whole answer.
  void write(const char* text, std::size_t size) {
    if (silent) return;
    std::string answer(text, size);
    if (garbage) {
      for (char& c : answer) {
        if (c != '#') c = static_cast<char>(c ^ 0x80);
      }
    }
    if (nohash) answer.pop_back();
    held_size_ += answer.size();
    held_.push_back({Clock::now() + delay, std::move(answer)});
    release(Clock::now());
  }

  void exchange(int ms) {
    release(Clock::now());
    port_.exchange(ms);
    if (!port_.connected()) forget();
  }

  // The box leaves the bus. It waits for no delay then.
  void hang_up() {
    release((Clock::time_point::max)());
    port_.hang_up();
  }

  bool session_begun() override {
    const bool begun = port_.session_begun();
    if (begun) forget();
    return begun;
  }
  bool connected() const override { return port_.connected(); }
  std::size_t room() override {
    const std::size_t room = port_.room();
    return room > held_size_ ? room - held_size_ : 0;
  }
  int read() override { return port_.read(); }

 private:
  using Clock = std::chrono::steady_clock;
  struct Answer {
    Clock::time_point due;
    std::string text;
  };

  void release(Clock::time_point now) {
    while (!held_.empty() && held_.front().due <= now) {  // in order, also when `delay` became shorter
      port_.write(held_.front().text.data(), held_.front().text.size());
      held_size_ -= held_.front().text.size();
      held_.pop_front();
    }
  }
  void forget() {
    held_.clear();
    held_size_ = 0;
  }

  TcpPort& port_;
  std::deque<Answer> held_;
  std::size_t held_size_ = 0;
};

}  // namespace sim

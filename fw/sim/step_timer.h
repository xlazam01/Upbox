// SPDX-License-Identifier: GPL-3.0-or-later
// TIM3 and TIM4 as far as the step pulses use them: a counter of 16 bits, one compare value, and an interrupt that can come
// late. Written from RM0444, chapter "output compare mode"; not compared with the MCU yet.
#pragma once

#include <cstdint>
#include <functional>

#include "stepper_drivers.h"
#include "upbox/stepper.h"

namespace sim {

class StepTimer : public upbox::StepPort {
 public:
  static constexpr std::uint32_t kTicksPerMs = upbox::kStepTicksHz / 1000;
  std::function<std::uint32_t()> latency = [] { return 4U; };  // from the match to the interrupt, in ticks
  std::uint32_t edges[2] = {};      // that the drivers saw, each channel
  std::uint32_t without_current = 0;  // of these, while ENN was high
  std::uint32_t uncounted[2] = {};    // edges that set a driver back
  std::uint32_t with_current = 0;     // of these, while its coils had current
  std::uint32_t disturbed = 0;        // calls of pulse() while a channel was open
  std::uint32_t shortest = 0xFFFFFFFF;  // ticks between two edges of one move
  std::uint64_t last_edge = 0;      // when, in ticks

  explicit StepTimer(StepperDrivers& drivers) : drivers_(drivers) {}

  void open(int channel, bool negative) override {
    channel_ = channel;
    negative_ = negative;
    running_ = true;
    high_ = flag_ = armed_ = false;
    first_ = true;
    zero_ = time_;
  }
  std::uint16_t now() const { return static_cast<std::uint16_t>(time_ - zero_); }
  std::uint16_t arm(std::uint16_t at, bool edge) override {
    at = reachable(at, now());
    high_ = flag_ = false;
    armed_ = true;
    edge_ = edge;
    const auto ahead = static_cast<std::uint16_t>(at - now());
    match_ = time_ + (ahead == 0 ? 65536 : ahead);  // the counter is there already, so a whole turn
    return at;
  }
  bool take() override {
    const bool flag = flag_;
    flag_ = false;
    return flag;
  }
  bool close() override {
    const bool flag = flag_;
    running_ = high_ = flag_ = armed_ = false;
    return flag;
  }
  // At once, although it takes up to 0.6 ms on the box.
  void pulse(int channel, bool negative, int count) override {
    sim::Tmc2209& driver = drivers_.driver[channel - 1];
    if (running_) ++disturbed;
    for (int i = 0; i < count; ++i) {
      ++uncounted[channel - 1];
      if (driver.coil_ma(drivers_.enabled, true) > 0) ++with_current;
      driver.pulse(negative, drivers_.enabled);
    }
  }
  void lock() override {}  // the interrupt runs only in run()
  void unlock() override {}

  // So many ticks go by. `interrupt` is that of the port.
  template <typename Interrupt>
  void run(std::uint32_t ticks, Interrupt interrupt) {
    const std::uint64_t end = time_ + ticks;
    while (true) {
      const std::uint64_t match = running_ && armed_ ? match_ : ~std::uint64_t{0};
      const std::uint64_t call = running_ && flag_ ? call_ : ~std::uint64_t{0};
      const std::uint64_t next = match < call ? match : call;
      if (next > end) break;
      time_ = next;
      if (match < call) {
        match_ += 65536;
        if (!flag_) call_ = time_ + latency();
        flag_ = true;
        if (edge_ && !high_) pulse();
        high_ = high_ || edge_;
      } else {
        interrupt();
      }
    }
    time_ = end;
  }
  std::uint64_t time() const { return time_; }

  void power_on() { running_ = high_ = flag_ = armed_ = false; }  // also a restart of the box

 private:
  void pulse() {
    ++edges[channel_ - 1];
    if (!drivers_.enabled) ++without_current;
    if (!first_ && time_ - last_edge < shortest) shortest = static_cast<std::uint32_t>(time_ - last_edge);
    first_ = false;
    last_edge = time_;
    drivers_.driver[channel_ - 1].pulse(negative_, drivers_.enabled);
  }

  StepperDrivers& drivers_;
  std::uint64_t time_ = 0, zero_ = 0, match_ = 0, call_ = 0;
  int channel_ = 1;
  bool negative_ = false, running_ = false, armed_ = false, edge_ = false, high_ = false, flag_ = false, first_ = true;
};

}  // namespace sim

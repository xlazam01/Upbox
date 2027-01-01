// SPDX-License-Identifier: GPL-3.0-or-later
// The motor drivers of the simulator, with an I/O expander that takes time and an eFuse that a test makes signal.
#pragma once

#include <functional>

#include "../../sim/stepper_drivers.h"

#include "upbox/motor_drivers.h"

struct FakeMotors : sim::StepperDrivers {
  bool answers = true;  // the I/O expander
  int busy = 0, left = 0;
  bool to = false, switching = false;
  int signal_reads = 0;  // so many reads of the eFuse show a fault
  int switched_on = 0, reads = 0;
  int signalled = 0;     // so many of the last reads in a row showed a fault
  std::function<void()> before_send;  // runs before each transfer on the wire to the drivers
  int fails = 0;                      // so many of the next switchings are not answered
  bool quiet = false;                 // the eFuse signals nothing, whatever is wrong
  int off_ms = 0, shortest_off = 1000000;  // how long the eFuse is off now, and the shortest time it was before it came on
  int late = 0;                       // the answers come so many ms late: the box asks once each ms

  void send(const std::uint8_t* bytes, std::size_t size) override {
    if (before_send) before_send();
    StepperDrivers::send(bytes, size);
    wait_ = late;
  }
  int receive() override {
    if (wait_ > 0) return --wait_, -1;
    return StepperDrivers::receive();
  }

  void switch_on(bool wanted) override {
    to = wanted;
    switching = true;
    left = busy;
    failing_ = fails > 0;
    if (failing_) --fails;
  }
  void read_fault() override {
    ++reads;
    counted_ = false;
    switching = false;
    left = busy;
  }
  State state() override {
    if (left > 0) {
      --left;
      return State::kBusy;
    }
    if (!answers) return State::kFailed;
    if (switching && failing_) return State::kFailed;
    if (switching) {
      if (to && !on) ++switched_on;
      on = to;
    } else {
      signals_ = !quiet && (low() || signal_reads > 0);
      if (signal_reads > 0) --signal_reads;
      if (!counted_) signalled = signals_ ? signalled + 1 : 0;
      counted_ = true;  // the box asks twice for each read
    }
    switching = false;
    return State::kDone;
  }
  void step(bool powered) {
    StepperDrivers::step(powered);
    if (on && off_ms > 0) shortest_off = off_ms < shortest_off ? off_ms : shortest_off;
    off_ms = on ? 0 : off_ms + 1;
  }
  double coil_ma(int channel, bool moving = false) const { return driver[channel - 1].coil_ma(enabled, moving); }

 private:
  int wait_ = 0;
  bool failing_ = false, counted_ = true;
};

// For tests without step pulses.
struct FakeStops : upbox::StepStop {
  void cut() override {}
  bool set_back(int, int) override { return true; }
};

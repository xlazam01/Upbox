// SPDX-License-Identifier: GPL-3.0-or-later
// Two TMC2209 on one wire behind one eFuse, as the simulator and the unit tests use them. Written from the datasheet, not
// from the code of the box, so that a wrong register shows.
#pragma once

#include <algorithm>
#include <array>
#include <cmath>
#include <cstddef>
#include <cstdint>
#include <deque>
#include <map>

#include "upbox/motor_drivers.h"

namespace sim {

class Tmc2209 {
 public:
  enum class Trouble { kNone, kAbsent, kNoise, kBroken, kDeaf, kStuck };
  // A bad answer: noise before it, a wrong checksum. Deaf: it answers, but takes no write. Stuck: the wire stays low.
  Trouble trouble = Trouble::kNone;
  int hot = 0;           // 0, 120, 143, 150 or 157 °C
  bool shorted = false;  // a coil to ground: shows while the bridges are on
  // Without supply it keeps its registers for `retain_ms`: the measured time from 12 V to its typical reset level (#550), not
  // a measured reset. The others are assumed and calculated (#346).
  int start_ms = 30, retain_ms = 240, retain_on_ms = 5;

  std::map<int, std::uint32_t> reg;
  int resets = 0, writes = 0;
  std::uint32_t position = 0;  // MSCNT
  std::int64_t shaft = 0;      // where the motor is, in 1/256 of a full step: only steps with current turn it
  bool counts_off = true;      // STEP with the coils off: assumed (#347), the datasheet says nothing against it
  bool snaps = false;          // a step puts MSCNT to the middle of a microstep, as the table on p. 61 can be read
  bool relaxes = false;        // without current the motor goes to the nearest full step

  Tmc2209() { reset(); }

  void reset() {  // the datasheet, chapter 5: reset values, with an OTP memory that nobody has programmed
    reg = {{0x00, 0x101}, {0x01, 1}, {0x02, 0}, {0x03, 0}, {0x10, 0x00011F10}, {0x11, 20}, {0x13, 0}, {0x14, 0},
           {0x22, 0}, {0x42, 0}, {0x6C, 0x10000053}, {0x70, 0xC10D0024}};
    position = 0;
    off_by_itself_ = false;
    ++resets;
  }
  // A rising edge on STEP.
  void pulse(bool negative, bool enabled) {
    if (!awake()) return;
    // Before mstep_reg_select is set, the pins MS1 and MS2 say 8 microsteps, or 32 for channel 2. Here 8.
    const std::uint32_t size = (reg.at(0x00) >> 7 & 1) == 0 ? 32 : 1U << std::min<std::uint32_t>(reg.at(0x6C) >> 24 & 15, 8);
    const bool current = coil_ma(enabled, true) > 0;
    if (!current && !counts_off) return;
    if (current) pull();
    if (snaps) position = position / size * size + size / 2;
    position = (negative ? position - size : position + size) & 1023;
    if (current) shaft += negative ? -static_cast<std::int64_t>(size) : size;
    still_ms_ = 0;
  }
  // 1 ms. `enabled`: ENN is low. `charged`: the capacitors still hold enough for it to answer.
  void step(bool supplied, bool enabled, bool charged = false) {
    if (still_ms_ < 100000) ++still_ms_;
    if (supplied) {
      gone_ms_ = 0;
      if (up_ms_ < start_ms) ++up_ms_;
    } else {
      up_ms_ = 0;
      const bool on = enabled && bridges();
      if (gone_ms_ < 1000000) gone_ms_ += on ? retain_ms / (retain_on_ms > 0 ? retain_on_ms : 1) : 1;
      if (gone_ms_ >= retain_ms && !blank_) reset(), blank_ = true;
    }
    if (supplied && up_ms_ >= start_ms) blank_ = false;
    answers_ = supplied ? awake() : answers_ && charged && !blank_;
    if ((shorted && supplied && enabled && bridges()) || hot >= 143) off_by_itself_ = true, reg[0x01] |= 2;
    if (hot < 143 && (!enabled || !bridges())) off_by_itself_ = false;
    if (coil_ma(enabled) > 0) {
      pull();
    } else if (relaxes) {
      shaft = (shaft >= 0 ? shaft / 256 : (shaft - 255) / 256) * 256 + 128;
    }
  }
  bool bridges() const { return (reg.at(0x6C) & 0xF) != 0; }
  bool awake() const { return up_ms_ >= start_ms; }
  bool stepped_within(int ms) const { return still_ms_ < ms; }

  // The RMS current of the coils at rest, or in a move, in mA.
  double coil_ma(bool enabled, bool moving = false) const {
    if (!enabled || !bridges() || !awake() || off_by_itself_) return 0;
    if ((reg.at(0x00) & 1) != 0) return 0;  // it follows VREF, which is at ground
    const std::uint32_t step = moving ? reg.at(0x10) >> 8 & 31 : reg.at(0x10) & 31;
    const double full_mv = (reg.at(0x6C) >> 17 & 1) != 0 ? 180 : 325;
    return (step + 1) / 32.0 * full_mv / 0.12 / 1.41421356;
  }
  // The current now: the run current until 2^20 clocks of 12 MHz after the last step and the time of TPOWERDOWN are over,
  // then one step less in each time of IHOLDDELAY (datasheet p. 24 and 27; not measured).
  double current_ma(bool enabled) const {
    const double off = coil_ma(enabled), run = coil_ma(enabled, true);
    const double since = still_ms_ - 87.4 - reg.at(0x11) * 21.85, each = (reg.at(0x10) >> 16 & 15) * 21.85;
    if (off == 0 || since > 32 * each) return off;
    const double one = run / ((reg.at(0x10) >> 8 & 31) + 1);
    return since < 0 ? std::max(run, off) : std::max(off, run - one * (1 + static_cast<int>(since / std::max(each, 1.0))));
  }
  bool spread() const { return (reg.at(0x00) >> 2 & 1) != 0; }

  static std::uint8_t crc(const std::uint8_t* bytes, std::size_t size) {  // x^8 + x^2 + x + 1, the low bit first
    unsigned rest = 0;
    for (std::size_t i = 0; i < size; ++i) {
      for (int bit = 0; bit < 8; ++bit) {
        const unsigned in = (bytes[i] >> bit & 1U) ^ (rest >> 7 & 1U);
        rest = (rest << 1 & 0xFF) ^ (in ? 7U : 0U);
      }
    }
    return static_cast<std::uint8_t>(rest);
  }
  void hear(std::uint8_t address, const std::uint8_t* p, std::size_t size, std::deque<std::uint8_t>& line) {
    if (!(awake() || answers_) || trouble == Trouble::kAbsent || trouble == Trouble::kStuck) return;
    if (size < 4 || (p[0] & 0xF) != 5 || p[1] != address || crc(p, size - 1) != p[size - 1]) return;
    const int at = p[2] & 0x7F;
    if ((p[2] & 0x80) != 0) {
      if (size != 8 || trouble == Trouble::kDeaf) return;
      const std::uint32_t value = std::uint32_t{p[3]} << 24 | std::uint32_t{p[4]} << 16 | std::uint32_t{p[5]} << 8 | p[6];
      reg[at] = at == 0x01 ? reg[at] & ~value : value;
      reg[0x02] = (reg[0x02] + 1) & 0xFF;
      ++writes;
      return;
    }
    if (size != 4) return;
    const std::uint32_t value = at == 0x6F ? status() : at == 0x6A ? position : reg.count(at) != 0 ? reg.at(at) : 0;
    std::array<std::uint8_t, 8> a = {5, 0xFF, p[2], static_cast<std::uint8_t>(value >> 24), static_cast<std::uint8_t>(value >> 16),
                                     static_cast<std::uint8_t>(value >> 8), static_cast<std::uint8_t>(value), 0};
    a[7] = static_cast<std::uint8_t>(crc(a.data(), 7) ^ (trouble == Trouble::kBroken ? 0x20 : 0));
    if (trouble == Trouble::kNoise) line.insert(line.end(), {0x00, 0x05, 0xFF, 0xA5});
    line.insert(line.end(), a.begin(), a.end());
  }

 private:
  // The coils pull the motor to the nearest place that fits MSCNT, up to two full steps away.
  void pull() {
    const std::int64_t ahead = (static_cast<std::int64_t>(position) - shaft) & 1023;
    shaft += ahead > 512 ? ahead - 1024 : ahead;
  }
  std::uint32_t status() const {  // DRV_STATUS
    std::uint32_t s = 1U << 31;   // at rest
    if (hot >= 120) s |= 1U << 0 | 1U << 8;
    if (hot >= 143) s |= 1U << 1 | 1U << 9;
    if (hot >= 150) s |= 1U << 10;
    if (hot >= 157) s |= 1U << 11;
    if (off_by_itself_ && shorted) s |= 1U << 2;
    return s;
  }
  int up_ms_ = 0, gone_ms_ = 0;
  int still_ms_ = 100000;      // since the last step
  bool blank_ = true;          // it has forgotten everything already
  bool off_by_itself_ = false;
  bool answers_ = false;       // with its supply, and without it until the capacitors are empty or it has forgotten everything
};

// The wire answers at once: its time is not simulated.
class StepperDrivers : public upbox::MotorPort, public upbox::MotorSupplyPort {
 public:
  Tmc2209 driver[2];
  bool shorted = false;  // behind the eFuse, which signals a fault while it is on
  bool on = false;       // the eFuse
  bool enabled = false;  // ENN is low
  // A load behind the eFuse, 0 for none. The eFuse limits the current, and signals after `slow_ms` of that.
  double load_ohm = 0, limit_a = 4.4, capacitors_uf = 224;  // 3.96 to 4.84 A (datasheet), 224 to 480 uF
  int slow_ms = 3;                                          // 2 to 7.5 ms (datasheet)
  // A motor that moves in StealthChop pushes its supply above 12 V in pulses, and the eFuse signals in each. Measured (#548):
  // 227 per second, 1.4 to 2.2 ms long. On the box only from about 17500 steps/s, and some 1.1 s after the first step.
  bool feeds_back = false;
  double pulse_ms = 1.8, period_ms = 1000.0 / 227, phase_ms = 0;

  void send(const std::uint8_t* bytes, std::size_t size) override {
    line_.assign(bytes, bytes + size);  // the echo
    for (int i = 0; i < 2; ++i) driver[i].hear(static_cast<std::uint8_t>(i), bytes, size, line_);
    for (const Tmc2209& d : driver) {
      if (d.trouble == Tmc2209::Trouble::kStuck) line_.assign(200, 0);
    }
  }
  int receive() override {
    if (line_.empty()) return -1;
    const int byte = line_.front();
    line_.pop_front();
    return byte;
  }
  void enable(bool on_now) override { enabled = on_now; }

  void switch_on(bool wanted) override { on = wanted; }
  void read_fault() override { signals_ = low(); }
  State state() override { return State::kDone; }
  bool fault() const override { return signals_; }

  void power_on() {  // also a restart of the box
    on = enabled = signals_ = false;
    volts_ = 0;
    over_ms_ = 0;
  }
  // From 12 V. Assumed for the eFuse at its limit; 10 mA for each driver (test plan 6.1: 20 mA for both).
  std::int32_t ma() const { return !on ? 0 : shorted ? 4400 : 20; }
  double volts() const { return volts_; }  // of the motor supply
  void step(bool powered) {  // 1 ms
    const bool over = on && powered && load_ohm > 0 && limit_a * load_ohm < 12;
    over_ms_ = over ? over_ms_ + 1 : 0;
    if (shorted) {
      volts_ = 0;
    } else if (on && powered) {
      volts_ = over ? limit_a * load_ohm : 12;
    } else {  // 47 V/s (measured), and twenty times as fast with current in the coils, as `retain_on_ms`
      volts_ = std::max(0.0, volts_ - 0.047 * (enabled && (driver[0].bridges() || driver[1].bridges()) ? 20 : 1));
      if (load_ohm > 0) volts_ *= std::exp(-1000 / (load_ohm * capacitors_uf));
    }
    const bool enough = volts_ >= 4.6;  // the highest limit of the datasheet, for a rising voltage
    // Without 12 V a driver would answer for a moment too, but whether it then counts steps is not known: it stays silent.
    for (Tmc2209& d : driver) d.step(on && powered && enough, enabled, !on && enough);
    const bool swings = feeds_back && on && powered && enabled &&
                        std::any_of(driver, driver + 2, [](const Tmc2209& d) { return !d.spread() && d.stepped_within(50); });
    fed_ms_ = swings ? fed_ms_ + 1 : -1;
  }

 protected:
  bool signals_ = false;
  // What the eFuse signals now.
  bool low() const {
    if (!on) return false;
    return shorted || over_ms_ > slow_ms || (fed_ms_ >= 0 && std::fmod(fed_ms_ + phase_ms, period_ms) < pulse_ms);
  }

 private:
  double volts_ = 0;
  int over_ms_ = 0, fed_ms_ = -1;
  std::deque<std::uint8_t> line_;
};

}  // namespace sim

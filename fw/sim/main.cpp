// SPDX-License-Identifier: GPL-3.0-or-later
//
// UpBox simulator: the firmware's control layer (fw/lib/upbox_control) on simulated parts, over TCP. README.md.

#include <algorithm>
#include <chrono>
#include <cmath>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <deque>
#include <iostream>
#include <iterator>
#include <mutex>
#include <optional>
#include <sstream>
#include <string>
#include <thread>
#include <vector>

#include "file_eeprom.h"
#include "home_switches.h"
#include "link_faults.h"
#include "optic.h"
#include "step_timer.h"
#include "stepper_drivers.h"
#include "tcp_port.h"
#include "upbox/control.h"
#include "upbox_version.h"

namespace {

constexpr std::uint16_t kDefaultPort = 8732;

// What a real box reports in `:46#` (docs/PROTOCOL.md).
constexpr std::uint8_t kPowerOnReset = 0x0C;
constexpr std::uint8_t kSoftwareReset = 0x14;
constexpr std::uint8_t kWatchdogReset = 0x24;
constexpr std::uint8_t kMarkerIdle = 7;
constexpr std::uint8_t kMarkerCommands = 6;

constexpr int kMaxSpeed = 1000;
constexpr int kMaxHomeSteps = 1000000;  // full steps

// The time of the box, which runs `speed` times as fast as real time. It goes in steps of 1 ms, and the main loop
// calls the tick of the control layer in each, so no time factor makes the box less exact. A PC that is too slow for
// the time factor makes the time of the box slower. While it is held, it goes on only for lines of standard input.
class SimClock {
 public:
  void set_speed(int speed) { speed_ = speed; }
  std::uint32_t now_ms() const { return static_cast<std::uint32_t>(ms_); }  // as on the box, it starts again after 49.7 days
  std::uint64_t total_ms() const { return ms_; }

  // The steps between two looks at the Host take kRound at most, however many are due (#498).
  void begin_round() {
    round_end_ = Clock::now() + kRound;
    cut_ = false;
  }
  bool cut() const { return cut_; }  // the last round left steps out that are due
  void end_round() { round_end_ = Clock::time_point::min(); }
  // Goes 1 ms on, if that is due. `line`: a line of standard input waits.
  bool step(bool line) {
    const Clock::time_point now = Clock::now();
    if (!due(now, line)) return false;
    if (now >= round_end_) {
      cut_ = true;
      // Too slow: what is missing is left out. Not at speed 1, where the box keeps real time.
      if (!held_ && speed_ > 1 && now - since_ > kMostBehind + real(ms_ - since_ms_)) restart_at(now - kMostBehind);
      return false;
    }
    ++ms_;
    return true;
  }

  void hold(bool on) {
    if (held_ && !on) restart_at(Clock::now());
    held_ = on;
  }
  // The line that acts now takes `ms` instead of 1.
  void wait(int ms) { next_line_ms_ = ms_ + static_cast<std::uint64_t>(ms); }
  bool takes_line() const { return ms_ >= next_line_ms_; }

 private:
  using Clock = std::chrono::steady_clock;
  static constexpr auto kRound = std::chrono::milliseconds(5);
  static constexpr auto kMostBehind = std::chrono::milliseconds(100);

  bool due(Clock::time_point now, bool line) const {
    if (held_) return ms_ + 1 < next_line_ms_ || line;
    const auto us = std::chrono::duration_cast<std::chrono::microseconds>(now - since_).count();
    return ms_ - since_ms_ < static_cast<std::uint64_t>(us) * static_cast<std::uint64_t>(speed_) / 1000;
  }
  Clock::duration real(std::uint64_t ms) const {
    return std::chrono::microseconds(ms * 1000 / static_cast<std::uint64_t>(speed_));
  }
  void restart_at(Clock::time_point since) {
    since_ = since;
    since_ms_ = ms_;
  }

  Clock::time_point since_ = Clock::now(), round_end_ = since_;
  std::uint64_t since_ms_ = 0;  // the time of the box at `since_`
  int speed_ = 1;
  bool held_ = false, cut_ = false;
  std::uint64_t ms_ = 0, next_line_ms_ = 0;
};

// 12 V at the input, and the input stage with limits near the middle of their ranges (README.md, input stage). An
// over-voltage cut-off comes first, and the measurement and the supply of the logic behind it. What the box knows of
// it can be older: the INA226 is read every 100 ms, and HSWAP_PGD is high without a supply, so a loss is seen that late.
// If 12 V is back before, HSWAP_PGD shows the loss while the hot-swap controller starts again. A measurement below 9 V
// stays until the next one, as on the box (#504).
class Input {
 public:
  static constexpr int kMaxMv = 30000;

  void set_mv(int mv) {
    if (mv > kCutOffMv) cut_off_ = true;
    if (mv <= kConnectMv) cut_off_ = false;
    mv_ = cut_off_ ? 0 : mv;
    if (mv_ < 9850 || mv_ > 15600) in_limits_ = false;
    if (mv_ >= 10200 && mv_ <= 15000) in_limits_ = true;
    update();
  }
  // By the firmware (IP-08).
  void switch_off(bool off) {
    if (off == off_) return;
    off_ = off;
    update();
  }
  void power_on() {
    good_ = off_ = false;
    in_limits_ = mv_ >= 10200 && mv_ <= 15000;
    update();
    starting_ = false;
    measured_mv_ = mv_;
    seen_ = mv_ >= kSeenMv;
  }
  // Once per millisecond of the box, after its tick. `bus_free`: no save keeps the INA226 waiting.
  void step(std::uint32_t now_ms, bool bus_free) {
    starting_ = false;
    if (!bus_free || now_ms - measured_ms_ < kPeriodMs) return;
    measured_ms_ = now_ms;
    measured_mv_ = mv_;
    seen_ = mv_ >= kSeenMv;
  }
  bool present() const { return mv_ > 0; }
  bool good() const { return good_; }  // it is switched through
  bool pgd() const { return !starting_ && (good_ || mv_ < kPgdMv); }
  bool known_good() const { return seen_ && pgd(); }
  int mv() const { return mv_; }  // behind the over-voltage cut-off
  int measured_mv() const { return measured_mv_; }
  std::uint32_t measured_ms() const { return measured_ms_; }

 private:
  static constexpr std::uint32_t kPeriodMs = 100;
  static constexpr int kSeenMv = 9000;
  static constexpr int kPgdMv = 5000;  // LM5069, 8.3.6: when VIN rises, PGD is high up to about 5 V. Not measured
  static constexpr int kCutOffMv = 15900, kConnectMv = 14500;  // calculated: off at 15.17 to 16.71 V, back from 13.85 V

  void update() {
    const bool was_good = good_;
    good_ = in_limits_ && !off_;
    if (good_ && !was_good) starting_ = true;
  }

  int mv_ = 12000, measured_mv_ = 12000;
  std::uint32_t measured_ms_ = 0;
  bool good_ = true, seen_ = true;
  bool in_limits_ = true, cut_off_ = false, off_ = false;
  bool starting_ = false;
};

// The switch of the input stage. What it remembers lasts through a restart, not through a power-on.
class SimInputSwitch final : public upbox::InputSwitchPort {
 public:
  explicit SimInputSwitch(Input& input) : input_(input) {}
  void switch_off(bool off) override { input_.switch_off(off); }
  void remember(bool latched) override { latched_ = latched; }
  bool remembered() const override { return latched_; }
  void power_on() { latched_ = false; }

 private:
  Input& input_;
  bool latched_ = false;
};

class SimBoard final : public upbox::Board {
 public:
  SimBoard(sim::LinkFaults& port, const Input& input) : port_(port), input_(input) {}

  void send(const char* text, std::size_t size) override { port_.write(text, size); }

  void restart(Restart into) override {
    updating_ = into == Restart::kBootloader;
    if (updating_) std::puts("bootloader: not simulated, the same firmware starts again");
    port_.hang_up();
    reset_flags_ = kSoftwareReset;
    last_marker_ = kMarkerCommands;
    safe_mode_ = false;
    restarting_ = true;
  }
  // The main loop hangs until the watchdog ends it.
  void watchdog() {
    port_.hang_up();
    reset_flags_ = kWatchdogReset;
    last_marker_ = kMarkerIdle;
    safe_mode_ = true;
    restarting_ = true;
  }

  void power_on() {
    reset_flags_ = kPowerOnReset;
    last_marker_ = 0;
    safe_mode_ = false;
    restarting_ = true;
  }

  // True from restart(), which returns here but never on the box, until started().
  bool restarting() const { return restarting_; }
  void started() { restarting_ = updating_ = false; }
  bool updating() const { return updating_; }  // it restarts through the bootloader

  const char* model() const override { return "BASE1"; }
  const char* firmware() const override { return upbox::kFirmwareVersion; }
  const char* serial() const override { return "51AB00000001"; }
  bool power_good() const override { return input_.known_good(); }
  bool switched_through() const override { return input_.pgd(); }
  bool crystal_ok() const override { return true; }
  bool safe_mode() const override { return safe_mode_; }
  std::uint8_t reset_flags() const override { return reset_flags_; }
  std::uint8_t last_marker() const override { return last_marker_; }

 private:
  sim::LinkFaults& port_;
  const Input& input_;
  std::uint8_t reset_flags_ = kPowerOnReset;
  std::uint8_t last_marker_ = 0;
  bool safe_mode_ = false;
  bool restarting_ = false;
  bool updating_ = false;
};

// The switches of the Power Outputs, with a load on each. What they remember lasts until the program ends, like in
// the box until it loses power. A shorted switch latches itself off and signals a fault, as a BTS7008 does, until its
// input was low for 100 ms.
class SimOutputs final : public upbox::PowerOutputPort {
 public:
  static constexpr int kCount = upbox::PowerOutputs::kCount;
  static constexpr std::int32_t kMaxMa = 50000;  // below the 57 A where the switch may protect itself

  SimOutputs(const SimClock& clock, const Input& input) : clock_(clock), input_(input) {}

  void write(std::uint8_t on) override {
    for (int i = 0; i < kCount; ++i) {
      Switch& s = switches_[i];
      const bool now_on = (on >> i & 1) != 0;
      if (s.on && !now_on) s.off_since_ms = clock_.now_ms();
      if (!s.on && now_on && clock_.now_ms() - s.off_since_ms >= 100) s.latched = false;
      s.on = now_on;
      if (s.on && s.shorted) s.latched = true;
    }
  }
  void remember(std::uint16_t state) override { memory_ = state; }
  bool remembered(std::uint16_t& state) const override {
    if (memory_) state = *memory_;
    return memory_.has_value();
  }
  bool sense_uv(int output, std::int32_t& uv) const override {
    const Switch& s = switches_[output - 1];
    uv = !input_.good() ? 0 : s.latched ? kClampUv : std::min(s.load_ma * 15000 / 148, kClampUv);  // the inverse of upbox::load_ma
    return true;
  }
  bool sense_now_uv(int output, std::int32_t& uv) const override { return sense_uv(output, uv); }
  bool sense_peak_uv(int output, std::int32_t& uv) const override { return sense_uv(output, uv); }  // steady loads
  void lock() override {}  // tick() runs in the same loop
  void unlock() override {}

  // The loads and shorts stay: they are outside the box.
  void power_on() {
    memory_.reset();
    for (Switch& s : switches_) s.on = s.latched = false;
  }

  std::int32_t total_ma() const {
    std::int32_t ma = 0;
    for (const Switch& s : switches_) {
      if (s.on && !s.latched) ma += s.load_ma;
    }
    return ma;
  }

  void load(int output, std::int32_t ma) {
    switches_[output - 1].load_ma = ma;
    switches_[output - 1].shorted = false;
  }
  void short_circuit(int output) {
    Switch& s = switches_[output - 1];
    s.shorted = true;
    if (s.on) s.latched = true;
  }

 private:
  static constexpr std::int32_t kClampUv = 3100000;  // the zener on the sense line
  struct Switch {
    std::int32_t load_ma;
    bool shorted = false;
    bool on = false;
    bool latched = false;
    std::uint32_t off_since_ms = 0;
  };
  const SimClock& clock_;
  const Input& input_;
  Switch switches_[kCount] = {{1500}, {800}, {300}};
  std::optional<std::uint16_t> memory_;
};

// The switches of the Dew Channels, with a strap on each. A shorted one behaves as on a Power Output.
class SimDew final : public upbox::DewChannelPort {
 public:
  static constexpr std::int32_t kMaxMa = 50000;

  SimDew(const SimClock& clock, const Input& input) : clock_(clock), input_(input) {}

  void write(std::uint8_t on) override {
    for (int i = 0; i < kCount; ++i) {
      Strap& s = straps_[i];
      const bool now_on = (on >> i & 1) != 0;
      if (s.on && !now_on) s.off_since_ms = clock_.now_ms();
      if (!s.on && now_on && clock_.now_ms() - s.off_since_ms >= 100) s.latched = false;
      s.on = now_on;
      if (s.on && s.shorted) s.latched = true;
    }
  }
  void remember(std::uint32_t state) override { memory_ = state; }
  bool remembered(std::uint32_t& state) const override {
    if (memory_) state = *memory_;
    return memory_.has_value();
  }
  void remember_cut(std::uint8_t cut) override { cut_ = cut; }
  std::uint8_t remembered_cut() const override { return cut_; }
  bool sense_uv(std::uint8_t, std::int32_t (&uv)[kCount]) override {
    for (int i = 0; i < kCount; ++i) {
      const Strap& s = straps_[i];
      uv[i] = s.latched ? kClampUv : std::min(s.load_ma * 15000 / 148, kClampUv);  // the inverse of upbox::load_ma
    }
    return true;
  }
  void lock() override {}  // tick() runs in the same loop
  void unlock() override {}

  // The straps stay: they are outside the box.
  void power_on() {
    memory_.reset();
    cut_ = 0;
    for (Strap& s : straps_) s.on = s.latched = false;
  }

  // Once per millisecond of the box: what the straps draw now goes into the mean.
  void step() {
    std::int32_t ma = 0;
    for (const Strap& s : straps_) {
      if (s.on && !s.latched && input_.good()) ma += s.load_ma;
    }
    sum_ += ma - drawn_[next_];
    drawn_[next_] = ma;
    next_ = (next_ + 1) % kMeanMs;
  }
  // What the strap turns into heat now.
  double watts(int channel) const {
    const Strap& s = straps_[channel - 1];
    return s.on && !s.latched && input_.good() ? s.load_ma / 1000.0 * input_.mv() / 1000 : 0;
  }
  std::int32_t now_ma() const { return drawn_[(next_ + kMeanMs - 1) % kMeanMs]; }
  // The mean over 100 ms, one period at 10 Hz, about as the INA226 of the box sees it.
  std::int32_t mean_ma() const { return sum_ / kMeanMs; }

  void load(int channel, std::int32_t ma) {
    straps_[channel - 1].load_ma = ma;
    straps_[channel - 1].shorted = false;
  }
  void short_circuit(int channel) {
    Strap& s = straps_[channel - 1];
    s.shorted = true;
    if (s.on) s.latched = true;
  }

 private:
  static constexpr std::int32_t kClampUv = 3100000;  // the zener on the sense line
  static constexpr int kMeanMs = 100;
  struct Strap {
    std::int32_t load_ma;
    bool shorted = false;
    bool on = false;
    bool latched = false;
    std::uint32_t off_since_ms = 0;
  };
  const SimClock& clock_;
  const Input& input_;
  Strap straps_[kCount] = {{1200}, {600}};
  std::int32_t drawn_[kMeanMs] = {};
  std::int32_t sum_ = 0;  // at most 100 * 100000
  int next_ = 0;
  std::optional<std::uint32_t> memory_;
  std::uint8_t cut_ = 0;
};

// The Light Output with a panel. Without the filters of the box, so its light and pin 3 follow at once.
class SimLight final : public upbox::LightPort {
 public:
  static constexpr int kMaxMv = 15000;
  enum class Wire { kPanel, kNone, kShort, kGround };

  explicit SimLight(const Input& input) : input_(input) {}

  std::uint32_t ua_per_volt() const override { return kUaPerVolt; }
  std::uint32_t full_code() const override { return kFullCode; }
  void set(std::uint16_t code) override { code_ = code; }
  bool sense_uv(std::int32_t& uv) override {
    uv = pin_mv() * 3000 / 23;  // the inverse of upbox::light_pin_mv
    return true;
  }
  void switch_supply(bool on) override { on_ = on; }
  State state() override { return State::kDone; }
  void lock() override {}  // tick() runs in the same loop
  void unlock() override {}

  void power_on() {
    on_ = false;
    code_ = 0;
  }
  bool supplied() const { return on_; }
  // The current of a nominal sink.
  std::int32_t ma() const {
    if (!on_ || !input_.good() || (wire != Wire::kPanel && wire != Wire::kShort)) return 0;
    return static_cast<std::int32_t>(std::int64_t{code_} * 3300 * kUaPerVolt / kFullCode / 1000000);  // at most 6.5e11
  }

  Wire wire = Wire::kPanel;
  int led_mv = 2500;  // the panel measured on the prototype: 2.5 V when dark, 2.9 V at 60 mA

 private:
  static constexpr std::uint32_t kUaPerVolt = 47741;
  static constexpr std::uint32_t kFullCode = 4095;
  static constexpr int kPanelOhm = 6;
  static constexpr int kSaturatedMv = 200;  // of the sink, when the panel leaves it nothing

  std::int32_t pin_mv() const {
    if (!on_ || !input_.good() || wire == Wire::kNone || wire == Wire::kGround) return 0;
    if (wire == Wire::kShort) return input_.mv();
    return std::max(input_.mv() - led_mv - ma() * kPanelOhm, kSaturatedMv);
  }

  const Input& input_;
  bool on_ = false;
  std::uint16_t code_ = 0;
};

// The STS3215 on the Flat Panel Port and its share in the supply. The bus itself is not simulated: an answer is there as
// soon as its packet is sent.
class SimServo final : public upbox::PanelSupplyPort, public upbox::ServoPort {
 public:
  enum class Trouble { kNone, kAbsent, kBroken, kNoise, kShort };
  SimServo(const Input& input, SimLight& light) : input_(input), light_(light) {}

  void switch_on(bool on) override { on_ = on; }
  void read_fault() override { signals_ = supplied() && trouble == Trouble::kShort; }
  State state() override { return State::kDone; }
  bool fault() const override { return signals_; }

  void send(const std::uint8_t* packet, std::size_t size) override {
    line_.clear();
    if (supplied_ms_ < kStartMs || trouble == Trouble::kAbsent || trouble == Trouble::kShort) return;
    if (size != 6 || packet[2] != kId || packet[4] != 1) return;  // only pings are sent so far
    if (trouble == Trouble::kNoise) line_ = {0x00, 0xFF, 0x5A, 0xFF, 0xFF};
    std::uint8_t answer[] = {0xFF, 0xFF, kId, 2, status, 0};
    answer[5] = static_cast<std::uint8_t>(upbox::servo_checksum(answer + 2, 3) ^ (trouble == Trouble::kBroken ? 1 : 0));
    line_.insert(line_.end(), std::begin(answer), std::end(answer));
  }
  int receive() override {
    if (line_.empty()) return -1;
    const int byte = line_.front();
    line_.pop_front();
    return byte;
  }

  void power_on() { on_ = false; }
  void step() { supplied_ms_ = supplied() ? std::min(supplied_ms_ + 1, kStartMs) : 0; }  // once per millisecond of the box
  std::int32_t ma() const { return supplied_ms_ == 0 || trouble == Trouble::kAbsent ? 0 : trouble == Trouble::kShort ? kLimitMa : kIdleMa; }

  Trouble trouble = Trouble::kAbsent;
  std::uint8_t status = 0;

 private:
  static constexpr std::uint8_t kId = 1;
  static constexpr int kStartMs = 500;  // assumed, not measured
  static constexpr std::int32_t kIdleMa = 30;     // specification A/0, 5-6
  static constexpr std::int32_t kLimitMa = 4500;  // of the eFuse, as measured (test plan 8.2)
  bool supplied() const { return (on_ || light_.supplied()) && input_.good(); }

  const Input& input_;
  SimLight& light_;
  bool on_ = false, signals_ = false;
  int supplied_ms_ = 0;
  std::deque<std::uint8_t> line_;
};

// The Fan Output with a 4-wire fan, about the Arctic P12 Pro of the bench: 720 rpm at 20 %, 3030 rpm at 100 %.
class SimFan final : public upbox::FanPort {
 public:
  enum class Trouble { kNone, kStall, kBlocked, kShort };

  explicit SimFan(const Input& input) : input_(input) {}

  void set_duty(std::int32_t percent) override { duty_ = percent; }
  std::uint32_t tach_edges() const override { return static_cast<std::uint32_t>(edges_); }
  void switch_supply(bool on) override {
    if (on && !on_ && trouble == Trouble::kStall) trouble = Trouble::kNone;
    on_ = on;
  }
  void read_fault() override { signals_ = on_ && trouble == Trouble::kShort && input_.good(); }
  State state() override { return State::kDone; }
  bool fault() const override { return signals_; }

  void power_on() { on_ = false; }
  // Once per millisecond of the box.
  void step() {
    const bool supplied = on_ && input_.good();
    if (!supplied) {
      supplied_ms_ = 0;
      if (rpm_ == 0) return;  // also without a fan: costs nothing
      ++gap_ms_;
    } else if (supplied_ms_++ == 0) {
      const bool turning = rpm_ > kTurningRpm;
      drive_ms_ = turning ? kTurningStartMs : kColdStartMs;
      tach_ms_ = turning && gap_ms_ < kLongGapMs ? kTurningStartMs : kTachMs;
      gap_ms_ = 0;
    }
    const bool driven = supplied && trouble == Trouble::kNone && supplied_ms_ > drive_ms_;
    if (trouble != Trouble::kNone) rpm_ = 0;  // held
    rpm_ += driven ? (142.5 + 28.875 * duty_ - rpm_) * kSpinPerMs : -rpm_ * kCoastPerMs;
    if (!driven && rpm_ < 1) rpm_ = 0;
    if (supplied_ms_ > tach_ms_) edges_ += rpm_ * kEdgesPerMs;  // the tach needs the supply
  }
  std::int32_t ma() const {
    if (!on_ || !input_.good()) return 0;
    return trouble == Trouble::kShort ? kLimitMa : trouble == Trouble::kNone ? static_cast<std::int32_t>(rpm_ / 30) : kHeldMa;
  }

  Trouble trouble = Trouble::kNone;

 private:
  // As measured on the bench, 2026-12-25: the first pulses come 1.5 s after a cold start and 4.2 to 4.4 s after a dropout
  // of 5 to 300 ms, 300 rpm as the mean over 1 s after 2.0 s and 4.6 to 4.8 s. After a gap of 1 or 2 s some pulses from
  // coasting come at 1.5 s, and it turns at 4.5 to 4.7 s. A fan that turns when its supply comes back waits longer.
  static constexpr std::int64_t kColdStartMs = 1200, kTurningStartMs = 3900, kTachMs = 1400;
  static constexpr std::int64_t kLongGapMs = 500;
  static constexpr double kTurningRpm = 50;
  static constexpr double kSpinPerMs = 1.0 / 3600, kCoastPerMs = 1.0 / 800;
  static constexpr double kEdgesPerMs = 1.0 / 30000;  // at 1 rpm
  static constexpr std::int32_t kLimitMa = 550;  // of the eFuse, as measured
  static constexpr std::int32_t kHeldMa = 20;
  const Input& input_;
  bool on_ = false, signals_ = false;
  std::int32_t duty_ = 0;
  double rpm_ = 0, edges_ = 0;
  std::int64_t supplied_ms_ = 0, gap_ms_ = 0, drive_ms_ = 0, tach_ms_ = 0;
};

// The INA226. The input carries what the outputs draw and the box itself.
class SimInputSensors final : public upbox::InputPort {
 public:
  SimInputSensors(const Input& input, const SimOutputs& outputs, const SimDew& dew, const SimLight& light,
                  const SimServo& servo, const sim::StepperDrivers& motors, const SimFan& fan, const upbox::InsideAirReader& air,
                  bool safe_mode)
      : input_(input), outputs_(outputs), dew_(dew), light_(light), servo_(servo), motors_(motors), fan_(fan), air_(air),
        safe_mode_(safe_mode) {}

  // Safe mode measures nothing (FW-05).
  bool input(upbox::InputSample& sample) const override {
    if (safe_mode_) return false;
    sample.shunt = shunt_of(dew_.mean_ma());
    sample.bus = static_cast<std::uint16_t>(input_.measured_mv() * 4 / 5);
    sample.at_ms = input_.measured_ms();
    return true;
  }
  bool shunt(upbox::ShuntReading& reading) const override {
    if (safe_mode_) return false;
    reading = reading_;
    return true;
  }
  bool inside_air(std::int32_t& tenths) const override {
    upbox::InsideAir air;
    if (!air_.read(air)) return false;
    tenths = air.temperature;
    return true;
  }

  // Once per millisecond of the box, after its other parts. The current alone is read as often as on the box, and shows
  // the pulses of the Dew Channels in this millisecond.
  void step(std::uint32_t now_ms, bool bus_free) {
    if (bus_free) reading_ = {shunt_of(dew_.now_ma()), now_ms};
  }

 private:
  static constexpr std::int32_t kIdleMa = 15;

  std::int16_t shunt_of(std::int32_t dew_ma) const {
    const std::int32_t ma = input_.good() ? kIdleMa + outputs_.total_ma() + dew_ma + light_.ma() + servo_.ma() + motors_.ma() + fan_.ma() : 0;
    // The inverse of upbox::input_ma. The largest product is 254673 * 121 + 62 = 3.0e7.
    return static_cast<std::int16_t>(std::min((ma * 121 + 62) / 125, 32767));
  }

  upbox::ShuntReading reading_ = {};
  const Input& input_;
  const SimOutputs& outputs_;
  const SimDew& dew_;
  const SimLight& light_;
  const SimServo& servo_;
  const sim::StepperDrivers& motors_;
  const SimFan& fan_;
  const upbox::InsideAirReader& air_;
  bool safe_mode_;
};

// Lines on standard input. A thread waits for them, and the main loop takes one in each millisecond of the box.
class Console {
 public:
  void start() {
    std::thread([this] {
      for (std::string line; std::getline(std::cin, line);) {
        const std::lock_guard<std::mutex> guard(mutex_);
        lines_.push_back(std::move(line));
      }
    }).detach();
  }
  bool has_line() {
    const std::lock_guard<std::mutex> guard(mutex_);
    return !lines_.empty();
  }
  std::optional<std::string> take() {
    const std::lock_guard<std::mutex> guard(mutex_);
    if (lines_.empty()) return std::nullopt;
    std::string line = std::move(lines_.front());
    lines_.pop_front();
    return line;
  }

 private:
  std::mutex mutex_;
  std::deque<std::string> lines_;
};

// What the sensors measure.
struct Sensors {
  static constexpr int kProbes = 4;  // 3 and 4 are on the Extension Module
  struct Air {
    double celsius, humidity;
  };
  std::optional<Air> ambient;
  std::optional<Air> inside = Air{25, 40};
  double mcu = 35;
  std::optional<double> probes[kProbes];
};

// An SHT40 that answers as long as it is there. Both return whether it did.
class SimSht40 {
 public:
  explicit SimSht40(const std::optional<Sensors::Air>& air) : air_(air) {}

  bool measure() {
    if (air_) measured_ = *air_;
    return air_.has_value();
  }
  bool receive(std::uint8_t data[upbox::sht40::kResultSize]) const {
    if (!air_) return false;
    encode((measured_.celsius + 45) / 175, data);
    encode((measured_.humidity + 6) / 125, data + 3);
    return true;
  }

 private:
  static void encode(double part, std::uint8_t data[3]) {
    const auto raw = static_cast<std::uint16_t>(part * 65535 + 0.5);
    data[0] = static_cast<std::uint8_t>(raw >> 8);
    data[1] = static_cast<std::uint8_t>(raw);
    data[2] = upbox::sht40::checksum(data[0], data[1]);
  }

  const std::optional<Sensors::Air>& air_;
  Sensors::Air measured_ = {};
};

// The Ambient Sensor. Its supply comes from USB or 12 V, so it is there whenever the box runs.
class SimAmbient final : public upbox::AmbientPort {
 public:
  explicit SimAmbient(const Sensors& sensors) : sensor_(sensors.ambient) {}

  void switch_on() override { ok_ = true; }
  void measure() override { ok_ = sensor_.measure(); }
  void receive(std::uint8_t data[upbox::sht40::kResultSize]) override { ok_ = sensor_.receive(data); }
  State state() override { return ok_ ? State::kDone : State::kFailed; }

 private:
  SimSht40 sensor_;
  bool ok_ = false;
};

class SimInsideAir final : public upbox::InsideAirPort {
 public:
  explicit SimInsideAir(const Sensors& sensors) : sensor_(sensors.inside) {}

  void measure() override { ok_ = sensor_.measure(); }
  void receive(std::uint8_t data[upbox::sht40::kResultSize]) override { ok_ = sensor_.receive(data); }
  State state() override { return ok_ ? State::kDone : State::kFailed; }

 private:
  SimSht40 sensor_;
  bool ok_ = false;
};

// The MCU measures itself through the functions of the box, with typical factory readings.
class SimMcu final : public upbox::McuPort {
 public:
  explicit SimMcu(const Sensors& sensors) : sensors_(sensors) {}

  bool temperature(std::int32_t& tenths) const override {
    constexpr std::uint16_t kAt30 = 1037, kAt130 = 1378;
    const double at_30 = upbox::adc_reference_uv(kAt30), at_130 = upbox::adc_reference_uv(kAt130);
    const double uv = at_30 + (sensors_.mcu - 30) / 100 * (at_130 - at_30);
    return upbox::mcu_temperature(static_cast<std::int32_t>(std::lround(uv)), kAt30, kAt130, tenths);
  }
  bool supply(std::int32_t& mv) const override {
    mv = 3300;
    return true;
  }

 private:
  const Sensors& sensors_;
};

// The inputs of the Dew Probes, with nominal NTCs.
class SimProbes final : public upbox::ProbePort {
 public:
  explicit SimProbes(const Sensors& sensors) : sensors_(sensors) {}

  bool probe(int probe, upbox::ProbeSample& sample) const override {
    const std::optional<double>& celsius = sensors_.probes[probe - 1];
    std::uint16_t code = 16360;  // open
    if (celsius) {
      const double r = std::exp(3950 * (1 / (*celsius + 273.15) - 1 / 298.15));  // the inverse of probe_temperature()
      code = static_cast<std::uint16_t>(upbox::ProbeSample::kFullScale * r / (r + 1) + 0.5);
    }
    sample = {code, code, code};
    return true;
  }

 private:
  const Sensors& sensors_;
};

// The status LEDs. While they are watched, each change is printed with the time of the box.
class SimLeds final : public upbox::LedPort {
 public:
  explicit SimLeds(const SimClock& clock) : clock_(clock) {}

  void show(bool green, bool red) override {
    if (green == green_ && red == red_) return;
    green_ = green;
    red_ = red;
    if (watched_) print();
  }
  State state() override { return State::kDone; }

  void power_on() { show(false, false); }
  void watch(bool on) {
    watched_ = on;
    if (on) print();
  }

 private:
  void print() const {
    std::printf("leds %llu %d %d\n", static_cast<unsigned long long>(clock_.total_ms()), green_ ? 1 : 0, red_ ? 1 : 0);
    std::fflush(stdout);
  }
  const SimClock& clock_;
  bool green_ = false, red_ = false, watched_ = false;
};

// The simulated box: its parts, and what happens to them from outside.
class Box {
 public:
  SimClock clock;
  Input input;
  sim::FileEeprom eeprom;
  sim::TcpPort port;
  sim::LinkFaults link{port};
  SimOutputs outputs{clock, input};
  SimDew dew{clock, input};
  SimLight light{input};
  SimServo servo{input, light};
  sim::StepperDrivers motors;
  sim::StepTimer steps{motors};
  sim::HomeSwitches home_switches;
  SimFan fan{input};
  SimLeds leds{clock};
  SimInputSwitch input_switch{input};
  SimBoard board{link, input};
  Sensors sensors;
  SimAmbient ambient{sensors};
  SimProbes probes{sensors};
  SimInsideAir inside{sensors};
  SimMcu mcu{sensors};

  // Once per millisecond of the box.
  void step(bool bus_free) {
    input.step(clock.now_ms(), bus_free);
    dew.step();
    servo.step();
    motors.step(input.good());
    home_switches.step(motors.driver[0].shaft, motors.driver[1].shaft);
    fan.step();
    for (int i = 0; i < SimDew::kCount; ++i) {
      if (!optics_[i]) continue;
      optics_[i]->step(0.001, dew.watts(i + 1), air_);
      sensors.probes[i] = optics_[i]->probe();
    }
  }

  // USB and 12 V both supply the logic. Without either the box is off.
  bool supplied() const { return port.plugged() || input.present(); }

  // One line of standard input (README.md). False if it is not understood; then it changes nothing.
  bool run(const std::string& line) {
    std::istringstream words(line);
    std::vector<std::string> w;
    for (std::string word; words >> word;) w.push_back(word);
    if (w.empty()) return false;
    const std::string& name = w[0];
    const std::size_t given = w.size() - 1;

    if (name == "load" && given == 2) {
      int output, ma;
      if (!number(w[1], 1, SimOutputs::kCount, output) || !number(w[2], 0, SimOutputs::kMaxMa, ma)) return false;
      outputs.load(output, ma);
    } else if (name == "short" && given == 1) {
      int output;
      if (!number(w[1], 1, SimOutputs::kCount, output)) return false;
      outputs.short_circuit(output);
    } else if (name == "dewload" && given == 2) {
      int channel, ma;
      if (!number(w[1], 1, SimDew::kCount, channel) || !number(w[2], 0, SimDew::kMaxMa, ma)) return false;
      dew.load(channel, ma);
    } else if (name == "dewshort" && given == 1) {
      int channel;
      if (!number(w[1], 1, SimDew::kCount, channel)) return false;
      dew.short_circuit(channel);
    } else if (name == "panel" && given == 1) {
      int mv;
      if (w[1] == "none") {
        light.wire = SimLight::Wire::kNone;
      } else if (w[1] == "short") {
        light.wire = SimLight::Wire::kShort;
      } else if (w[1] == "ground") {
        light.wire = SimLight::Wire::kGround;
      } else if (number(w[1], 0, SimLight::kMaxMv, mv)) {
        light.wire = SimLight::Wire::kPanel;
        light.led_mv = mv;
      } else {
        return false;
      }
    } else if (name == "servo" && given == 1) {
      if (w[1] == "ok") {
        servo.trouble = SimServo::Trouble::kNone;
        servo.status = 0;
      } else if (w[1] == "none") {
        servo.trouble = SimServo::Trouble::kAbsent;
      } else if (w[1] == "broken") {
        servo.trouble = SimServo::Trouble::kBroken;
      } else if (w[1] == "noise") {
        servo.trouble = SimServo::Trouble::kNoise;
      } else if (w[1] == "short") {
        servo.trouble = SimServo::Trouble::kShort;
      } else {
        return false;
      }
    } else if (name == "servo" && given == 2 && w[1] == "status") {
      int status;
      if (!number(w[2], 0, 255, status)) return false;
      servo.status = static_cast<std::uint8_t>(status);
    } else if (name == "driver" && given == 2) {
      int channel;
      if (!number(w[1], 1, 2, channel)) return false;
      sim::Tmc2209& driver = motors.driver[channel - 1];
      if (w[2] == "ok") {
        driver.trouble = sim::Tmc2209::Trouble::kNone;
        driver.hot = 0;
      } else if (w[2] == "none") {
        driver.trouble = sim::Tmc2209::Trouble::kAbsent;
      } else if (w[2] == "noise") {
        driver.trouble = sim::Tmc2209::Trouble::kNoise;
      } else if (w[2] == "reset") {
        driver.reset();
      } else if (int hot; w[2] == "120" || w[2] == "143" || w[2] == "150" || w[2] == "157") {
        if (!number(w[2], 120, 157, hot)) return false;
        driver.hot = hot;
      } else {
        return false;
      }
    } else if (name == "home" && given == 2) {
      int channel;
      if (!number(w[1], 1, 2, channel)) return false;
      sim::HomeContact& contact = home_switches.contact[channel - 1];
      if (w[2] == "off") {
        contact.cable_off = true;
      } else if (w[2] == "on") {
        contact.cable_off = false;
      } else {
        return false;
      }
    } else if (name == "home" && given == 3) {
      int channel, steps;
      if (!number(w[1], 1, 2, channel) || !number(w[3], -kMaxHomeSteps, kMaxHomeSteps, steps) || steps == 0) return false;
      if (w[2] != "closes" && w[2] != "opens") return false;
      home_switches.contact[channel - 1].fit(w[2] == "opens", motors.driver[channel - 1].shaft, steps);
    } else if (name == "motorsupply" && given == 1) {
      if (w[1] != "ok" && w[1] != "short" && w[1] != "feedback") return false;
      motors.shorted = w[1] == "short";
      motors.feeds_back = w[1] == "feedback";
    } else if (name == "fan" && given == 1) {
      if (w[1] == "ok") {
        fan.trouble = SimFan::Trouble::kNone;
      } else if (w[1] == "stall") {
        fan.trouble = SimFan::Trouble::kStall;
      } else if (w[1] == "blocked") {
        fan.trouble = SimFan::Trouble::kBlocked;
      } else if (w[1] == "short") {
        fan.trouble = SimFan::Trouble::kShort;
      } else {
        return false;
      }
    } else if (name == "12v" && given == 1) {
      int mv;
      if (!number(w[1], 0, Input::kMaxMv, mv)) return false;
      const bool was_on = supplied();
      input.set_mv(mv);
      if (supplied() != was_on) power_on();
    } else if (name == "unplug" && given == 0) {
      port.unplug();
      if (!supplied()) power_on();
    } else if (name == "replug" && given == 0) {
      const bool was_on = supplied();
      port.replug();
      if (!was_on) power_on();
    } else if (name == "powercut" && given == 0) {
      const bool plugged = port.plugged();
      port.unplug();
      if (plugged) port.replug();
      power_on();
    } else if (name == "watchdog" && given == 0) {
      if (!supplied()) return false;
      board.watchdog();
    } else if (name == "silent") {
      return set_flag(w, link.silent);
    } else if (name == "garbage") {
      return set_flag(w, link.garbage);
    } else if (name == "nohash") {
      return set_flag(w, link.nohash);
    } else if (name == "delay" && given == 1) {
      int ms;
      if (!number(w[1], 0, 60000, ms)) return false;
      link.delay = std::chrono::milliseconds(ms);
    } else if (name == "hold") {
      bool on;
      if (!set_flag(w, on)) return false;
      clock.hold(on);
    } else if (name == "wait" && given == 1) {
      int ms;
      if (!number(w[1], 1, kMaxWaitMs, ms)) return false;
      clock.wait(ms);
    } else if (name == "leds") {
      bool on;
      if (!set_flag(w, on)) return false;
      leds.watch(on);
    } else if (name == "time" && given == 0) {
      std::printf("time %llu\n", static_cast<unsigned long long>(clock.total_ms()));
      std::fflush(stdout);
      clock.end_round();  // so what the Host sent before is taken before the next `time` is answered
    } else if (name == "eeprom" && given == 1 && (w[1] == "silent" || w[1] == "ok")) {
      eeprom.silent = w[1] == "silent";
    } else if (name == "eeprom" && given == 2 && w[2] == "bad") {
      const bool both = w[1] == "both";
      if (!both && w[1] != "a" && w[1] != "b") return false;
      bool kept = true;
      if (both || w[1] == "a") kept = eeprom.damage(0);
      if (both || w[1] == "b") kept = eeprom.damage(1) && kept;
      if (!kept) std::fputs("the EEPROM file cannot be written\n", stderr);
    } else if (name == "ambient") {
      if (!set_air(w, sensors.ambient)) return false;
      if (sensors.ambient) air_ = sensors.ambient->celsius;
    } else if (name == "optic" && given == 2) {
      int channel;
      if (!number(w[1], 1, SimDew::kCount, channel)) return false;
      const auto kind = std::find_if(std::begin(sim::kOptics), std::end(sim::kOptics),
                                     [&w](const sim::OpticKind& k) { return w[2] == k.name; });
      if (kind == std::end(sim::kOptics)) return false;
      dew.load(channel, kind->strap_ma);
      optics_[channel - 1].emplace(*kind, air_);
    } else if (name == "inside") {
      return set_air(w, sensors.inside);
    } else if (name == "mcu" && given == 1) {
      double celsius;
      if (!number(w[1], -40.0, 125.0, celsius)) return false;
      sensors.mcu = celsius;
    } else if (name == "probe" && given == 2) {
      int probe;
      double celsius;
      if (!number(w[1], 1, Sensors::kProbes, probe)) return false;
      if (w[2] == "none") {
        sensors.probes[probe - 1].reset();
      } else if (number(w[2], -40.0, 125.0, celsius)) {
        sensors.probes[probe - 1] = celsius;
      } else {
        return false;
      }
      if (probe <= SimDew::kCount) optics_[probe - 1].reset();
    } else {
      return false;
    }
    return true;
  }

 private:
  static constexpr int kMaxWaitMs = 86400000;  // a day
  double air_ = 10;  // around the optics, also after the Ambient Sensor was unplugged
  std::optional<sim::Optic> optics_[SimDew::kCount];

  // Also when it goes off: what it forgets, it has forgotten when it comes back.
  void power_on() {
    input.power_on();
    input_switch.power_on();
    outputs.power_on();
    dew.power_on();
    leds.power_on();
    board.power_on();
  }

  static bool number(const std::string& text, double low, double high, double& value) {
    char* end;
    value = std::strtod(text.c_str(), &end);
    return *end == '\0' && value >= low && value <= high;
  }
  static bool number(const std::string& text, int low, int high, int& value) {
    char* end;
    const long v = std::strtol(text.c_str(), &end, 10);
    value = static_cast<int>(v);
    return *end == '\0' && v >= low && v <= high;
  }
  // The word with temperature and humidity, or with `none`.
  static bool set_air(const std::vector<std::string>& w, std::optional<Sensors::Air>& to) {
    if (w.size() == 2 && w[1] == "none") {
      to.reset();
      return true;
    }
    Sensors::Air air;
    if (w.size() != 3 || !number(w[1], -40.0, 125.0, air.celsius) || !number(w[2], 0.0, 100.0, air.humidity)) return false;
    to = air;
    return true;
  }
  // The word alone, or with `off`.
  static bool set_flag(const std::vector<std::string>& w, bool& flag) {
    if (w.size() > 2 || (w.size() == 2 && w[1] != "off")) return false;
    flag = w.size() == 1;
    return true;
  }
};

int usage(const char* program) {
  std::fprintf(stderr,
               "usage: %s [--port N] [--eeprom FILE] [--speed N] [--pty LINK]\n"
               "  --port N       TCP port on 127.0.0.1 and ::1, 0 picks a free one (default %u)\n"
               "  --eeprom FILE  keep the stored settings and positions in FILE; without it they are lost at the end\n"
               "  --speed N      the time of the box runs N times as fast, 1 to %d\n"
               "  --pty LINK     Linux: also a pseudo terminal, with LINK as a symbolic link to it\n"
               "Lines on standard input: load <output> <mA>, short <output>, 12v <mV>,\n"
               "  dewload <channel> <mA>, dewshort <channel>, panel <mV|none|short|ground>,\n"
               "  servo <ok|none|broken|noise|short>, servo status <n>, fan <ok|stall|blocked|short>,\n"
               "  driver <n> <ok|none|noise|reset|120|143|150|157>, motorsupply <ok|short|feedback>,\n"
               "  home <n> <closes|opens> <full steps>, home <n> <off|on>,\n"
               "  silent, garbage, nohash (each also with off), delay <ms>, unplug, replug, powercut, watchdog,\n"
               "  eeprom <a|b|both> bad, eeprom <silent|ok>, ambient <t> <rh>, ambient none, probe <n> <t>, probe <n> none,\n"
               "  optic <channel> <bare|strap|lens|plate>,\n"
               "  inside <t> <rh>, inside none, mcu <t>, hold, hold off, wait <ms>, time,\n"
               "  leds, leds off\n",
               program, static_cast<unsigned>(kDefaultPort), kMaxSpeed);
  return 2;
}

bool whole_number(const char* text, long low, long high, long& value) {
  char* end;
  value = std::strtol(text, &end, 10);
  return *text != '\0' && *end == '\0' && value >= low && value <= high;
}

}  // namespace

int main(int argc, char** argv) {
  long port_number = kDefaultPort;
  long speed = 1;
  const char* eeprom_file = nullptr;
  const char* pty_link = nullptr;
  for (int i = 1; i < argc; i += 2) {
    if (i + 1 == argc) return usage(argv[0]);
    const char* const value = argv[i + 1];
    if (std::strcmp(argv[i], "--port") == 0) {
      if (!whole_number(value, 0, 65535, port_number)) return usage(argv[0]);
    } else if (std::strcmp(argv[i], "--eeprom") == 0) {
      eeprom_file = value;
    } else if (std::strcmp(argv[i], "--speed") == 0) {
      if (!whole_number(value, 1, kMaxSpeed, speed)) return usage(argv[0]);
    } else if (std::strcmp(argv[i], "--pty") == 0 && *value != '\0') {
      pty_link = value;
    } else {
      return usage(argv[0]);
    }
  }

  static Box box;
  box.clock.set_speed(static_cast<int>(speed));
  std::string error;
  if (eeprom_file != nullptr && !box.eeprom.open(eeprom_file, error)) {
    std::fprintf(stderr, "%s\n", error.c_str());
    return 1;
  }
  sim::TcpPort& port = box.port;
  if (!port.listen(static_cast<std::uint16_t>(port_number)) || (pty_link != nullptr && !port.add_pty(pty_link))) {
    std::fprintf(stderr, "%s\n", port.error().c_str());
    return 1;
  }

  // Tests read this line to learn the port.
  std::printf("UpBox simulator on socket://127.0.0.1:%u", static_cast<unsigned>(port.port()));
  if (port.has_ipv6()) std::printf(" and socket://[::1]:%u", static_cast<unsigned>(port.port()));
  if (pty_link != nullptr) std::printf(" and %s", pty_link);
  std::puts("");
  std::fflush(stdout);

  static Console console;  // its thread runs until the program ends
  console.start();
  const auto run_line = [] {
    if (!box.clock.takes_line()) return;
    const std::optional<std::string> line = console.take();
    if (line && !box.run(*line)) std::fprintf(stderr, "not understood: %s\n", line->c_str());
  };
  std::optional<upbox::AmbientReader> ambient;
  std::optional<upbox::InsideAirReader> inside_air;
  std::optional<SimInputSensors> input_sensors;
  static std::optional<upbox::Control> control;
  while (true) {
    while (!box.supplied()) {
      box.link.exchange(box.clock.cut() ? 0 : 1);
      box.clock.begin_round();
      while (!box.supplied() && box.clock.step(console.has_line())) run_line();
    }
    // As boot.cpp does with the register that holds both.
    if (box.board.updating() && box.input_switch.remembered()) box.dew.remember_cut(0);
    box.board.started();
    // A restart keeps only what the box keeps.
    ambient.emplace(box.ambient);
    inside_air.emplace(box.inside);
    input_sensors.emplace(box.input, box.outputs, box.dew, box.light, box.servo, box.motors, box.fan, *inside_air, box.board.safe_mode());
    box.leds.power_on();
    box.servo.power_on();
    box.motors.power_on();
    box.steps.power_on();
    box.light.power_on();  // every start switches all of these off, because it resets the I/O expander
    box.fan.power_on();
    control.emplace(box.eeprom, box.outputs, box.dew, box.light, box.servo, box.servo, box.motors, box.motors, box.steps, box.home_switches, box.fan, box.leds, box.input_switch, *input_sensors, *ambient, box.probes,
                    *inside_air, box.mcu, box.link, box.board);
    control->start();
    while (!box.board.restarting()) {
      // A save goes on without waiting for the Host, and so do steps that are due.
      box.link.exchange(control->bus_idle() && !box.clock.cut() ? 1 : 0);
      box.clock.begin_round();
      while (!box.board.restarting() && box.clock.step(console.has_line())) {
        run_line();
        if (box.board.restarting()) break;
        box.steps.run(sim::StepTimer::kTicksPerMs, [] { control->step(); });
        control->tick(box.clock.now_ms());
        box.step(control->bus_idle());
        input_sensors->step(box.clock.now_ms(), control->bus_idle());
        const bool safe = box.board.safe_mode();  // then the LEDs alone use the bus
        if (!safe) ambient->poll(box.clock.now_ms(), true);  // the simulated parts share no bus
        if (!safe) inside_air->poll(box.clock.now_ms(), true);
        control->regulate(box.clock.now_ms());
        if (!safe) {
          control->poll_trip(box.clock.now_ms(), control->bus_idle());
          control->poll_positions(box.clock.now_ms(), control->bus_idle());
          control->poll_light(box.clock.now_ms(), control->bus_idle());
          control->poll_motors(box.clock.now_ms(), control->bus_idle());
          control->poll_fan(box.clock.now_ms(), control->bus_idle());
        }
        control->poll_leds(box.clock.now_ms(), control->bus_idle());
        if (!control->bus_idle()) control->poll(box.clock.now_ms(), true);  // a save takes its time of the box
      }
      if (!box.board.restarting()) control->poll(box.clock.now_ms(), true);
    }
    std::fflush(stdout);
  }
}

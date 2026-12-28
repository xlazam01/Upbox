// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/dew_channels.h"

#include <algorithm>

namespace upbox {

namespace {
constexpr Key kBoot[DewChannels::kCount] = {Key::dew_1_boot, Key::dew_2_boot};
constexpr Key kManual[DewChannels::kCount] = {Key::dew_1_manual, Key::dew_2_manual};
constexpr Key kMax[DewChannels::kCount] = {Key::dew_1_max, Key::dew_2_max};
constexpr Key kTrip[DewChannels::kCount] = {Key::dew_1_trip_ma, Key::dew_2_trip_ma};
constexpr Key kGain[DewChannels::kCount] = {Key::cal_dew_1, Key::cal_dew_2};

// What a reset keeps, 11 bits per channel: the duty in 7, the mode in 2, latched by overcurrent, latched by the switch.
constexpr int kBitsPerChannel = DewChannels::kStateBits / DewChannels::kCount;
constexpr int kModeAt = 7, kOvercurrentAt = 9, kSwitchFaultAt = 10;

class Lock {
 public:
  explicit Lock(DewChannelPort& port) : port_(port) { port_.lock(); }
  ~Lock() { port_.unlock(); }
  Lock(const Lock&) = delete;
  Lock& operator=(const Lock&) = delete;

 private:
  DewChannelPort& port_;
};
}  // namespace

void DewChannels::start(bool safe) {
  const Lock lock(port_);
  safe_ = safe;
  std::uint32_t before;
  const bool reset = port_.remembered(before);
  for (int i = 0; i < kCount; ++i) {
    Channel& c = channels_[i];
    if (reset) {
      const std::uint32_t s = before >> (kBitsPerChannel * i);
      c.duty = static_cast<std::uint8_t>(std::min<std::uint32_t>(s & 0x7F, 100));
      if ((s >> kOvercurrentAt & 1) != 0) overcurrent_ |= bit(i + 1);
      if ((s >> kSwitchFaultAt & 1) != 0) switch_fault_ |= bit(i + 1);
      const std::uint32_t mode = s >> kModeAt & 3;
      if (mode <= static_cast<std::uint32_t>(Mode::kAutomatic) && (latched() & bit(i + 1)) == 0) c.mode = static_cast<Mode>(mode);
    } else {
      c.duty = static_cast<std::uint8_t>(settings_.value(kManual[i]));
      c.mode = static_cast<Mode>(settings_.value(kBoot[i]));
    }
    if (safe) c.limit = reset ? c.duty : 0;
    if (reset && c.mode == Mode::kAutomatic) {
      c.automatic = c.duty;
      if (!safe) c.duty = static_cast<std::uint8_t>(settings_.value(kManual[i]));  // only one duty was kept
    }
  }
  // A power-on starts without a reduction. In safe mode nobody measures the input, so nothing may go up again.
  total_ = reset ? kMostTotal - std::min<int>(port_.remembered_cut(), kMostTotal - 1) : kMostTotal;
  remember_total(total_);
  if (safe) {
    int share[kCount];
    for (int channel = 1; channel <= kCount; ++channel) share[channel - 1] = heats(channel) ? applied(channel) : 100;
    for (int i = 0; i < kCount; ++i) channels_[i].share = static_cast<std::uint8_t>(share[i]);
  }
  align(1);
  port_.write(0);
  remember();
  started_ = true;
}

void DewChannels::tick(std::uint32_t now_ms, bool powered) {
  if (!started_) return;
  now_ms_ = now_ms;
  if (powered) judge();
  watch_supply(powered);
  bool changed = false;
  for (Channel& c : channels_) {
    if (c.clearing && now_ms - c.clear_ms >= kClearMs) c.clearing = false, changed = true;
    if (allowed(c) != c.kept) changed = true;  // `dew.n.max` was changed
  }
  if (changed) remember();
  drive(powered);
}

void DewChannels::judge() {
  if (pins_ == 0) return;
  std::int32_t uv[kCount];
  measured_ = port_.sense_uv(pins_, uv);
  if (!measured_) return;  // only the switch itself protects
  for (int channel = 1; channel <= kCount; ++channel) {
    if ((pins_ & bit(channel)) != 0) judge(channel, uv[channel - 1]);
  }
}

void DewChannels::judge(int channel, std::int32_t uv) {
  Channel& c = channels_[channel - 1];
  if (!heats(channel)) return;  // switched off since the last tick
  if (c.blank < kBlankMs && ++c.blank < kBlankMs) return;
  if (uv >= kFaultUv) return latch(channel, switch_fault_);

  if (c.count < kMean) {
    ++c.count;
  } else {
    c.sum -= c.readings[c.next];
  }
  c.readings[c.next] = uv;
  c.sum += uv;
  c.next = c.next + 1 == kMean ? 0 : c.next + 1;

  c.limits.follow(settings_.value(kGain[channel - 1]), settings_.value(kTrip[channel - 1]));
  c.fast_ms = uv > c.limits.limit() ? c.fast_ms + 1 : 0;
  // sum / count > limit, without the division. At most 8.4e5 (6 A) * 44 = 3.7e7.
  c.slow_ms = c.sum >= (c.limits.other() + 1) * c.count ? c.slow_ms + 1 : 0;
  if (c.fast_ms >= kFastMs || c.slow_ms >= kSlowMs) latch(channel, overcurrent_);
}

void DewChannels::watch_supply(bool powered) {
  if (powered && !powered_) powered_ms_ = now_ms_;
  if (powered && now_ms_ - powered_ms_ >= kSteadyMs) steady_ = true;
  const bool lost = !powered && powered_ && steady_;
  powered_ = powered;

  const std::uint8_t suspects = pins_ | before_;
  if (lost && suspects != 0) {
    for (int channel = 1; channel <= kCount; ++channel) {
      if ((suspects & bit(channel)) == 0 || !heats(channel)) continue;
      if (++channels_[channel - 1].losses >= kLosses) latch(channel, overcurrent_);
    }
    paused_ = true;
    pause_ms_ = now_ms_;
    return;
  }
  if (paused_) {
    if (!powered) pause_ms_ = now_ms_;  // a loss can last 0.42 s, and more can follow (#469)
    if (now_ms_ - pause_ms_ < kPauseMs) return;
    paused_ = false;
    next_trial();
  } else if (trial_ != 0) {
    // 12 V held through an on-time and the millisecond after it, or through a whole period.
    const bool over = (suspects & bit(trial_)) == 0 ||
                      (now_ms_ - tried_ms_) * static_cast<std::uint32_t>(settings_.value(Key::dew_pwm_hz)) >= kPeriod;
    if (heats(trial_) && !(powered && tried_ && over)) return;
    channels_[trial_ - 1].losses = 0;
    next_trial();
  }
}

void DewChannels::next_trial() {
  trial_ = 0;
  tried_ = false;
  for (int channel = kCount; channel >= 1; --channel) {
    if (channels_[channel - 1].losses == 0) continue;
    if (heats(channel)) {
      trial_ = channel;
    } else {
      channels_[channel - 1].losses = 0;
    }
  }
  align(trial_ != 0 ? trial_ : 1);
}

// The next period of `channel` begins with the next drive(), and those of the others spread behind it.
void DewChannels::align(int channel) {
  for (int i = 0; i < kCount; ++i) {
    const int behind = (i + 1 - channel + kCount) % kCount * kPeriod / kCount;
    channels_[i].phase = kPeriod - settings_.value(Key::dew_pwm_hz) - behind;
    channels_[i].credit = 0;
  }
}

// Each period gives a channel its duty as credit, and each millisecond of on-time costs what the phase grows by. What is
// left goes into the next period, so the duty is right on average also where 1 % of a period is no whole millisecond.
void DewChannels::drive(bool powered) {
  const int step = settings_.value(Key::dew_pwm_hz);
  std::uint8_t pins = 0;
  for (int channel = 1; channel <= kCount; ++channel) {
    Channel& c = channels_[channel - 1];
    const int now = applied(channel);
    c.phase += step;
    const bool begins = c.phase >= kPeriod;
    if (begins) c.phase -= kPeriod;
    if (!powered || now == 0 || held(channel)) {
      c.credit = 0;
      continue;
    }
    if (begins) c.credit += now * (kPeriod / 100);
    if (now == 100) {
      c.credit = 0;
    } else if (c.credit < step) {
      continue;
    } else {
      c.credit -= step;
    }
    pins |= bit(channel);
    if (trial_ == channel && !tried_) {
      tried_ = true;
      tried_ms_ = now_ms_;
    }
  }
  before_ = pins_;
  if (pins != pins_) port_.write(pins);
  pins_ = pins;
}

// What was measured while the channel was on does not count after it.
void DewChannels::forget(Channel& c) {
  c.credit = c.losses = c.blank = c.fast_ms = c.slow_ms = 0;
  c.sum = 0;
  c.count = c.next = 0;
}

void DewChannels::latch(int channel, std::uint8_t& kind) {
  Channel& c = channels_[channel - 1];
  c.mode = Mode::kOff;
  forget(c);
  kind |= bit(channel);
  remember();
}

// Keeps the duty that is allowed now: after a watchdog reset nobody knows `dew.n.max`. The reduction is kept beside it,
// so that the duty before it can come back. A reset between the two writes must not find more heat than before or after.
void DewChannels::remember() {
  const int total = kept_total();
  if (total < total_kept_) remember_total(total);
  std::uint32_t state = 0;
  for (int i = 0; i < kCount; ++i) {
    Channel& c = channels_[i];
    c.kept = static_cast<std::uint8_t>(allowed(c));
    std::uint32_t s = c.kept;
    // Not one that is being cleared: a reset would switch it on at once (FW-12).
    if (!c.clearing) s |= static_cast<std::uint32_t>(c.mode) << kModeAt;
    if ((overcurrent_ & bit(i + 1)) != 0) s |= 1U << kOvercurrentAt;
    if ((switch_fault_ & bit(i + 1)) != 0) s |= 1U << kSwitchFaultAt;
    state |= s << (kBitsPerChannel * i);
  }
  port_.remember(state);
  if (total > total_kept_) remember_total(total);
}

void DewChannels::remember_total(int total) {
  total_kept_ = total;
  port_.remember_cut(static_cast<std::uint8_t>(kMostTotal - total));
}

// In safe mode a channel gets no more when the other one goes off, so the next run must not give it more either.
int DewChannels::kept_total() const {
  if (!safe_ || total_ == kMostTotal) return total_;
  int now = 0;
  bool less = false;
  for (int channel = 1; channel <= kCount; ++channel) {
    now += applied(channel);
    less = less || applied(channel) < wanted(channel);
  }
  return less ? std::min(total_, now) : total_;
}

void DewChannels::limit_total(int percent) {
  const Lock lock(port_);
  const int total = std::clamp(percent, 1, kMostTotal);
  if (total == total_) return;
  int before[kCount];
  for (int channel = 1; channel <= kCount; ++channel) before[channel - 1] = applied(channel);
  total_ = total;
  for (int channel = 1; channel <= kCount; ++channel) {
    if (applied(channel) < before[channel - 1]) channels_[channel - 1].credit = 0;  // ends its pulse with the next tick
  }
  if (kept_total() != total_kept_) remember_total(kept_total());
}

// The parts add up to the limit exactly: were each rounded down, every reset in safe mode would take 1 % more.
int DewChannels::applied(int channel) const {
  const int want = wanted(channel);
  if (want == 0) return 0;
  int all = 0, before = 0;
  for (int other = 1; other <= kCount; ++other) {
    if (other < channel) before += wanted(other);
    all += wanted(other);
  }
  // The products are at most 200 * 200.
  const int part = all > total_ ? std::max((before + want) * total_ / all - before * total_ / all, 1) : want;
  return std::min<int>(part, channels_[channel - 1].share);
}

bool DewChannels::reduced(int channel) const {
  const Lock lock(port_);
  return applied(channel) < wanted(channel);
}

DewChannels::Heat DewChannels::heat() const {
  const Lock lock(port_);
  Heat h = {0, 0, false, 0};
  for (int channel = 1; channel <= kCount; ++channel) {
    if (!heats(channel)) continue;
    if (held(channel)) {
      h.waits = true;
      continue;
    }
    const Channel& c = channels_[channel - 1];
    const int now = applied(channel);
    h.duty += now;
    h.least += 1;
    // At most 39072 mA (test_sense_voltage_to_current) * 100, twice.
    if (measured_ && c.count != 0) h.ma_percent += load_ma(c.sum / c.count, settings_.value(kGain[channel - 1])) * now;
  }
  return h;
}

int DewChannels::manual(int channel) const {
  const Lock lock(port_);
  return channels_[channel - 1].duty;
}

DewChannels::State DewChannels::state(int channel, bool powered) const {
  if (!powered) return State::kNotAvailable;
  const Lock lock(port_);
  if ((switch_fault_ & bit(channel)) != 0) return State::kSwitchFault;
  if ((overcurrent_ & bit(channel)) != 0) return State::kOvercurrent;
  return channels_[channel - 1].mode != Mode::kOff ? State::kOn : State::kOff;
}

int DewChannels::limited(const Channel& c, int duty) const {
  return std::min<int>({duty, c.limit, settings_.value(kMax[&c - channels_])});
}

int DewChannels::automatic(int channel) const {
  const Lock lock(port_);
  return limited(channels_[channel - 1], channels_[channel - 1].automatic);
}

// 0 % is off-time like that between two pulses, so what was measured stays. The next tick remembers the duty.
void DewChannels::set_automatic(int channel, int duty) {
  const Lock lock(port_);
  Channel& c = channels_[channel - 1];
  if (c.mode == Mode::kAutomatic) c.automatic = static_cast<std::uint8_t>(duty);
}

bool DewChannels::can_heat(int channel) const {
  const Lock lock(port_);
  return !held(channel);
}

int DewChannels::duty(int channel, bool powered) const {
  const Lock lock(port_);
  return powered && !held(channel) ? applied(channel) : 0;
}

std::uint8_t DewChannels::latched() const { return overcurrent_ | switch_fault_; }

bool DewChannels::current_ma(int channel, bool powered, std::int32_t& ma) const {
  if (!powered) return false;
  const Lock lock(port_);
  const Channel& c = channels_[channel - 1];
  ma = 0;
  if (!heats(channel) || held(channel)) return true;
  if (!measured_ || c.count == 0) return false;
  ma = load_ma(c.sum / c.count, settings_.value(kGain[channel - 1]));
  return true;
}

protocol::Error DewChannels::set(int channel, Mode mode, int duty, bool powered) {
  if (channel < 1 || channel > 4 || duty > 100) return protocol::Error::kBadParameter;
  if (channel > kCount) return protocol::Error::kNotAvailable;
  if (mode != Mode::kOff && !powered) return protocol::Error::kNotAvailable;

  const Lock lock(port_);
  if (mode != Mode::kOff && (latched() & bit(channel)) != 0) return protocol::Error::kLatchedFault;
  Channel& c = channels_[channel - 1];
  // Automatic mode goes on from the duty that is applied now, or would be without a reduction.
  if (mode == Mode::kAutomatic && c.mode != mode) {
    c.automatic = static_cast<std::uint8_t>(wanted(channel));
    ++c.starts;
  }
  if (duty != kSameDuty) c.duty = static_cast<std::uint8_t>(duty);
  c.mode = mode;
  if (!heats(channel)) forget(c);  // the next tick switches it off
  remember();
  return protocol::Error::kNone;
}

protocol::Error DewChannels::clear(int channel) {
  if (channel < 1 || channel > 4) return protocol::Error::kBadParameter;
  if (channel > kCount) return protocol::Error::kNotAvailable;
  const Lock lock(port_);
  if ((latched() & bit(channel)) == 0) return protocol::Error::kNone;
  overcurrent_ &= static_cast<std::uint8_t>(~bit(channel));
  switch_fault_ &= static_cast<std::uint8_t>(~bit(channel));
  channels_[channel - 1].clearing = true;
  channels_[channel - 1].clear_ms = now_ms_;
  remember();
  return protocol::Error::kNone;
}

}  // namespace upbox

// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/power_outputs.h"

#include <algorithm>

namespace upbox {

namespace {
constexpr Key kProtect[PowerOutputs::kCount] = {Key::po_1_protect, Key::po_2_protect, Key::po_3_protect};
constexpr Key kGain[PowerOutputs::kCount] = {Key::cal_po_1, Key::cal_po_2, Key::cal_po_3};
constexpr Key kTrip[PowerOutputs::kCount] = {Key::po_1_trip_ma, Key::po_2_trip_ma, Key::po_3_trip_ma};
constexpr Key kInrush[PowerOutputs::kCount] = {Key::po_1_inrush_ms, Key::po_2_inrush_ms, Key::po_3_inrush_ms};
constexpr Key kRetry[PowerOutputs::kCount] = {Key::po_1_retry, Key::po_2_retry, Key::po_3_retry};

// What a reset keeps, 15 bits: per output on, latched by overcurrent, latched by the switch, then 2 bits of retries.
constexpr int kOvercurrentAt = PowerOutputs::kCount;
constexpr int kSwitchFaultAt = 2 * PowerOutputs::kCount;
constexpr int kRetriesAt = 3 * PowerOutputs::kCount;
constexpr std::uint8_t kAll = (1U << PowerOutputs::kCount) - 1;

class Lock {
 public:
  explicit Lock(PowerOutputPort& port) : port_(port) { port_.lock(); }
  ~Lock() { port_.unlock(); }
  Lock(const Lock&) = delete;
  Lock& operator=(const Lock&) = delete;

 private:
  PowerOutputPort& port_;
};
}  // namespace

void PowerOutputs::start() {
  const Lock lock(port_);
  std::uint16_t before;
  if (port_.remembered(before)) {
    on_ = before & kAll;
    overcurrent_ = before >> kOvercurrentAt & kAll;
    switch_fault_ = before >> kSwitchFaultAt & kAll;
    for (int i = 0; i < kCount; ++i) channels_[i].retries = before >> (kRetriesAt + 2 * i) & 3;
  } else {
    on_ = bit(1);  // the Host Output has no `boot` setting: it is always on
    if (settings_.value(Key::po_2_boot) != 0) on_ |= bit(2);
    if (settings_.value(Key::po_3_boot) != 0) on_ |= bit(3);
  }
  write();
  remember();
  started_ = true;
}

void PowerOutputs::tick(std::uint32_t now_ms, bool powered, bool switched) {
  if (!started_) return;
  now_ms_ = now_ms;
  if (!ticked_) {  // every time from before the start counts from here
    for (Channel& c : channels_) c.since_ms = c.on_ms = c.below_fast = c.empty_ms = now_ms;
    ticked_ = true;
  }
  judge_losses(now_ms, powered, switched);
  for (int output = 1; output <= kCount; ++output) {
    Channel& c = channels_[output - 1];
    if (c.clearing) {
      if (now_ms - c.since_ms < kClearMs) continue;
      c.clearing = false;
      if ((on_ & bit(output)) != 0) {
        switch_on(output, now_ms);
        write();
        remember();
      }
    } else if ((on_ & bit(output)) != 0) {
      judge(output, now_ms, powered);
    } else if ((overcurrent_ & bit(output)) == 0 || (switch_fault_ & bit(output)) != 0 || c.retries >= kRetries) {
      continue;
    } else if (settings_.value(kRetry[output - 1]) == 0) {  // switched off while it waits: that ends it
      c.retries = kRetries;
      remember();
    } else if (powered && now_ms - c.since_ms >= kRetryMs) {
      ++c.retries;
      overcurrent_ &= static_cast<std::uint8_t>(~bit(output));
      switch_on(output, now_ms);
      write();
      remember();
    }
  }
}

// Latches at most one output: 12 V may come back for the others then.
void PowerOutputs::judge_losses(std::uint32_t now_ms, bool powered, bool switched) {
  if (lost_ && now_ms - lost_ms_ > kBesideMs) {  // every output has had its time to count this loss
    lost_ = false;
    int guilty = 0;
    for (int output = 1; output <= kCount; ++output) {
      if (channels_[output - 1].losses.enough()) guilty = output;
    }
    // A healthy Host that charges its capacitors at every restart is seen more often than the short on another output.
    // So the Host Output is latched only if no other output has a loss from the same time.
    if (guilty == 1) {
      int most = 0;
      for (int output = 2; output <= kCount; ++output) {
        const int losses = channels_[output - 1].losses.recent(lost_ms_);
        if (losses <= most) continue;
        most = losses;
        guilty = output;
      }
    }
    if (guilty != 0) {
      latch(guilty, overcurrent_, now_ms);
      for (Channel& c : channels_) c.losses.clear();
    }
  }

  if (powered && !powered_) powered_ms_ = now_ms;
  if (powered && now_ms - powered_ms_ >= kSteadyMs) steady_ = true;
  // Not only while `powered_`: after a loss in which the input was measured below 9 V that is false for 0.1 s (#504).
  const bool opened = !switched && switched_ && !(measured_loss_ && now_ms - lost_ms_ <= kSameLossMs);
  if (!switched) open_ms_ = now_ms;
  const bool measured = !powered && powered_ && now_ms - open_ms_ > kSameLossMs;
  if ((opened || measured) && steady_) {
    lost_ = true;
    lost_ms_ = now_ms;
    measured_loss_ = measured;
    for (Channel& c : channels_) c.counted = false;
  }
  powered_ = powered;
  switched_ = switched;
  for (int output = 1; output <= kCount; ++output) count_loss(output, now_ms);
}

void PowerOutputs::count_loss(int output, std::uint32_t now_ms) {
  Channel& c = channels_[output - 1];
  if ((on_ & bit(output)) == 0 || c.clearing || now_ms - c.on_ms < kBlankMs) return;
  const std::int32_t gain = settings_.value(kGain[output - 1]);
  const std::int32_t trip_ma = settings_.value(kTrip[output - 1]);
  std::int32_t uv;
  c.fast = port_.sense_now_uv(output, uv) && overload(uv, gain, trip_ma, 15);
  if (!c.fast) {
    c.long_ms = 0;
  } else if (c.long_ms < kLongMs) {
    ++c.long_ms;
  }
  if (c.long_ms == kLongMs) {
    c.high = false;
    c.losses.clear();
    return;
  }
  if (port_.sense_peak_uv(output, uv) && overload(uv, gain, trip_ma, 20)) {
    c.high = true;
    c.high_ms = now_ms;
  }
  // The sample can come before the loss or after it.
  if (!lost_ || c.counted || !c.high || now_ms - c.high_ms > kBesideMs) return;
  c.counted = true;
  c.losses.add(lost_ms_);
}

void PowerOutputs::judge(int output, std::uint32_t now_ms, bool powered) {
  Channel& c = channels_[output - 1];
  if (now_ms - c.on_ms < kBlankMs) return;
  std::int32_t uv;
  const bool measured = port_.sense_now_uv(output, uv);
  if (!measured) uv = 0;  // only the switch itself protects
  if (uv >= kFaultUv) return latch(output, switch_fault_, now_ms);

  const std::int32_t gain = settings_.value(kGain[output - 1]);
  const std::int32_t trip_ma = settings_.value(kTrip[output - 1]);
  const std::int32_t reading = slow_reading(uv, gain);
  const std::int32_t level = slow_level(trip_ma);
  c.recent.add(uv);
  // A load that is on already starts when 12 V comes, which the box notices only later. Not a question of the balance:
  // what is left in it would take the inrush time from a healthy load after a short loss. A pulsed overload is no new
  // load.
  if (!powered && reading <= level && !c.recent.above(gain, level)) c.since_ms = now_ms;
  const bool inrush = now_ms - c.since_ms < static_cast<std::uint32_t>(settings_.value(kInrush[output - 1]));
  // Raised above the load, to keep it on. If the load is still above the level, the 2 s go on, and the balance grows with
  // its limit: else the next pause of a pulsed overload would use it up. A pulsed one whose mean over 44 ms is just below
  // the new level now gets new 2 s, so a Host that raises the level again and again can keep it on.
  if ((level > c.level || gain < c.gain) && !c.recent.above(gain, level)) {
    c.balance = 0;
    c.empty_ms = now_ms;
  } else if (level > c.level && c.balance != 0) {
    // Without a reading the balance was not cut to a lower level, and raised_balance() needs that.
    c.balance = raised_balance(std::min(c.balance, kPauseMs * c.level), c.level, level);
  }
  c.level = level;
  c.gain = gain;
  if (inrush) {
    c.balance = 0;
  } else if (measured) {
    c.balance = std::clamp<std::int32_t>(c.balance + reading - level, 0, kPauseMs * level);
  } else {
    ++c.empty_ms;  // the balance stays, and this millisecond does not count
  }
  if (c.balance == 0) c.empty_ms = now_ms;
  if (inrush || !c.fast) c.below_fast = now_ms;
  if (now_ms - c.below_fast >= kFastMs || now_ms - c.empty_ms >= kSlowMs) latch(output, overcurrent_, now_ms);
}

void PowerOutputs::switch_on(int output, std::uint32_t now_ms) {
  on_ |= bit(output);
  Channel& c = channels_[output - 1];
  c.since_ms = c.on_ms = c.below_fast = c.empty_ms = now_ms;
  c.balance = 0;
  c.recent.clear();
  forget_losses(c);
}

// An output that leaves "on" takes no losses with it.
void PowerOutputs::forget_losses(Channel& c) {
  c.high = false;
  c.long_ms = 0;
  c.losses.clear();
}

void PowerOutputs::latch(int output, std::uint8_t& kind, std::uint32_t now_ms) {
  on_ &= static_cast<std::uint8_t>(~bit(output));
  write();
  kind |= bit(output);
  Channel& c = channels_[output - 1];
  forget_losses(c);
  c.since_ms = now_ms;
  // Settled now: a setting that changes later must not switch a latched output on (FW-53).
  if (settings_.value(kRetry[output - 1]) == 0) c.retries = kRetries;
  remember();
}

void PowerOutputs::write() {
  std::uint8_t pins = on_;
  for (int output = 1; output <= kCount; ++output) {
    if (channels_[output - 1].clearing) pins &= static_cast<std::uint8_t>(~bit(output));
  }
  port_.write(pins);
}

void PowerOutputs::remember() {
  unsigned on = on_;  // without those that are being cleared: a reset would switch them on at once (FW-12)
  for (int i = 0; i < kCount; ++i) {
    if (channels_[i].clearing) on &= ~(1U << i);
  }
  unsigned state = on | static_cast<unsigned>(overcurrent_) << kOvercurrentAt |
                   static_cast<unsigned>(switch_fault_) << kSwitchFaultAt;
  for (int i = 0; i < kCount; ++i) state |= static_cast<unsigned>(channels_[i].retries) << (kRetriesAt + 2 * i);
  port_.remember(static_cast<std::uint16_t>(state));
}

PowerOutputs::State PowerOutputs::state(int output, bool powered) const {
  if (!powered) return State::kNotAvailable;
  const Lock lock(port_);
  if ((switch_fault_ & bit(output)) != 0) return State::kSwitchFault;
  if ((overcurrent_ & bit(output)) != 0) return State::kOvercurrent;
  return (on_ & bit(output)) != 0 ? State::kOn : State::kOff;
}

std::uint8_t PowerOutputs::latched() const {
  const Lock lock(port_);
  return overcurrent_ | switch_fault_;
}

bool PowerOutputs::current_ma(int output, bool powered, std::int32_t& ma) const {
  switch (state(output, powered)) {
    case State::kNotAvailable:
      return false;
    case State::kOn:
      break;
    default:
      ma = 0;  // the sense pin of an output that is off carries only fault signals
      return true;
  }
  std::int32_t uv;
  if (!port_.sense_uv(output, uv) || uv >= kFaultUv) return false;
  ma = load_ma(uv, settings_.value(kGain[output - 1]));
  return true;
}

protocol::Error PowerOutputs::set(int output, bool on, bool force, bool powered) {
  if (output < 1 || output > kCount + 1) return protocol::Error::kBadParameter;
  if (output > kCount || (on && !powered)) return protocol::Error::kNotAvailable;  // FW-08: off works without 12 V
  if (!on && !force && settings_.value(kProtect[output - 1]) != 0) return protocol::Error::kProtected;

  const Lock lock(port_);
  const bool latched = ((overcurrent_ | switch_fault_) & bit(output)) != 0;
  if (on) {
    if (latched) return protocol::Error::kLatchedFault;
    // One that is on already gets no new inrush time. One that is being cleared comes on when that is over.
    if (channels_[output - 1].clearing) {
      on_ |= bit(output);
    } else if ((on_ & bit(output)) == 0) {
      switch_on(output, now_ms_);
    }
  } else if (latched) {
    channels_[output - 1].retries = kRetries;
  } else {
    on_ &= static_cast<std::uint8_t>(~bit(output));
    forget_losses(channels_[output - 1]);
  }
  write();
  remember();
  return protocol::Error::kNone;
}

protocol::Error PowerOutputs::clear(int output) {
  if (output < 1 || output > kCount + 1) return protocol::Error::kBadParameter;
  if (output > kCount) return protocol::Error::kNotAvailable;
  const Lock lock(port_);
  Channel& c = channels_[output - 1];
  c.retries = 0;
  if (((overcurrent_ | switch_fault_) & bit(output)) != 0) {
    overcurrent_ &= static_cast<std::uint8_t>(~bit(output));
    switch_fault_ &= static_cast<std::uint8_t>(~bit(output));
    c.clearing = true;
    c.since_ms = now_ms_;
  }
  remember();
  return protocol::Error::kNone;
}

}  // namespace upbox

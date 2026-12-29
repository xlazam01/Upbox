// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/dew_control.h"

#include <algorithm>

namespace upbox {

namespace {
constexpr Key kOffset[DewChannels::kCount] = {Key::dew_1_offset, Key::dew_2_offset};
constexpr Key kFallback[DewChannels::kCount] = {Key::dew_1_fallback, Key::dew_2_fallback};
constexpr Key kMax[DewChannels::kCount] = {Key::dew_1_max, Key::dew_2_max};
}  // namespace

int duty_without_probe(std::int32_t spread, std::int32_t offset, std::int32_t max) {
  const std::int32_t part = std::clamp<std::int32_t>(offset + 50 - spread, 0, 100);  // 100 is 10 °C, the whole slope
  return static_cast<int>((part * max + 50) / 100);
}

void ProbeLoop::start(int duty, std::int32_t error, std::int32_t max) {
  integral_ = std::clamp<std::int32_t>(duty * kUnit - error * kProportional, 0, max * kUnit);
}

int ProbeLoop::step(std::int32_t error, std::int32_t max, bool heating) {
  const std::int32_t top = max * kUnit;
  integral_ = std::min(integral_, top);  // `max` was lowered
  const std::int32_t wanted = error * kProportional + integral_;
  // At a limit the integral part does not grow further into it.
  const bool stuck = (wanted >= top && error > 0) || (wanted <= 0 && error < 0);
  if (heating && !stuck) integral_ = std::clamp<std::int32_t>(integral_ + error * kIntegral, 0, top);
  return static_cast<int>((std::clamp<std::int32_t>(error * kProportional + integral_, 0, top) + kUnit / 2) / kUnit);
}

void DewControl::poll(std::uint32_t now_ms, bool powered) {
  if (!started_) {
    started_ = true;
    last_ms_ = now_ms;
    new_air_.found(now_ms);
  }
  if (now_ms - last_ms_ < kPeriodMs) return;
  last_ms_ += kPeriodMs;
  look_at_the_air(now_ms);
  for (int channel = 1; channel <= DewChannels::kCount; ++channel) regulate(channel, now_ms, powered);
}

// The reader still gives a reading that is some seconds old, so the age is that of the reading.
void DewControl::look_at_the_air(std::uint32_t now_ms) {
  std::uint32_t age_ms;
  if (ambient_.read(air_, now_ms, age_ms)) {
    air_known_ = true;
    new_air_.found(now_ms - age_ms);
  } else {
    new_air_.not_found(now_ms, kAirMs);
  }
}

void DewControl::regulate(int channel, std::uint32_t now_ms, bool powered) {
  Channel& c = state_[channel - 1];
  std::int32_t probe = 0;
  ProbeSample sample;
  const bool has_probe = probes_.probe(channel, sample) && probe_temperature(sample, probe);
  if (has_probe) {
    c.probe.there();
  } else {
    c.probe.not_found(now_ms, kProbeMs);
  }

  if (channels_.mode(channel) != DewChannels::Mode::kAutomatic) return;
  const std::int32_t max = settings_.value(kMax[channel - 1]);
  const std::int32_t offset = settings_.value(kOffset[channel - 1]);
  const std::uint32_t start = channels_.automatic_starts(channel);
  int duty;
  if (new_air_.over()) {
    duty = std::min<int>(settings_.value(kFallback[channel - 1]), max);
    c.follows = false;
  } else if (!air_known_) {
    return;  // it keeps what it had at the start
  } else if (has_probe) {
    const std::int32_t error = air_.dew_point + offset - probe;
    if (!c.follows || c.start != start) c.loop.start(channels_.automatic(channel), error, max);
    c.follows = true;
    c.start = start;
    duty = c.loop.step(error, max, powered && channels_.can_heat(channel) && !channels_.reduced(channel));
  } else if (!c.probe.over()) {
    return;
  } else {
    duty = duty_without_probe(air_.temperature - air_.dew_point, offset, max);
    c.follows = false;
  }
  channels_.set_automatic(channel, duty);
}

}  // namespace upbox

// SPDX-License-Identifier: GPL-3.0-or-later
// The automatic mode of the Dew Channels (FW-21 to FW-24): once a second it finds the duty of each automatic channel from
// the Ambient Sensor and the Dew Probes. It needs no Host.
#pragma once

#include <cstdint>

#include "upbox/ambient.h"
#include "upbox/dew_channels.h"
#include "upbox/dew_probe.h"
#include "upbox/settings.h"

namespace upbox {

// FW-22, without a probe. `spread`: air temperature minus dew point, 0.1 °C. In %.
int duty_without_probe(std::int32_t spread, std::int32_t offset, std::int32_t max);

// FW-21, with a probe: a proportional and an integral part, once a second.
class ProbeLoop {
 public:
  // Goes on from the duty that is applied now, or would be without a reduction (FW-14). `error`: how much the probe is
  // too cold, 0.1 °C.
  void start(int duty, std::int32_t error, std::int32_t max);
  // Returns the duty in %. `heating`: the last duty reached the strap, all of it; if not, there is nothing to learn
  // from it.
  int step(std::int32_t error, std::int32_t max, bool heating);

 private:
  // The unit is 1/300 %, in which both parts are whole numbers. A probe is at most 330 °C from its target, so the
  // largest value is 3300 * 600 + 30000 = 2.0e6.
  static constexpr std::int32_t kUnit = 300;
  static constexpr std::int32_t kProportional = 2 * kUnit;  // 20 % per °C
  static constexpr std::int32_t kIntegral = 1;              // kProportional / 600 s
  std::int32_t integral_ = 0;
};

class DewControl {
 public:
  DewControl(DewChannels& channels, const Settings& settings, const AmbientReader& ambient, const ProbePort& probes)
      : channels_(channels), settings_(settings), ambient_(ambient), probes_(probes) {}

  // The main loop calls this all the time. `powered`: 12 V reaches the switches.
  void poll(std::uint32_t now_ms, bool powered);

 private:
  static constexpr std::uint32_t kPeriodMs = 1000;

  // True once something was missing for so long. It never says so too early: the time counts from the first look that
  // did not find it. It stays true, also when the counter of the milliseconds wraps.
  class Missing {
   public:
    void found(std::uint32_t at_ms) { since_ms_ = at_ms, looking_ = true, over_ = false; }
    void not_found(std::uint32_t now_ms, std::uint32_t limit_ms) {
      if (!looking_) found(now_ms);
      if (now_ms - since_ms_ >= limit_ms) over_ = true;
    }
    void there() { looking_ = over_ = false; }
    bool over() const { return over_; }

   private:
    std::uint32_t since_ms_ = 0;
    bool looking_ = false, over_ = false;
  };
  static constexpr std::uint32_t kAirMs = 60000;   // then `fallback` (FW-23)
  static constexpr std::uint32_t kProbeMs = 5000;  // then FW-22

  struct Channel {
    ProbeLoop loop;
    bool follows = false;       // the loop set the last duty, in the start of the automatic mode below
    std::uint32_t start = 0;
    Missing probe;
  };

  void look_at_the_air(std::uint32_t now_ms);
  void regulate(int channel, std::uint32_t now_ms, bool powered);

  DewChannels& channels_;
  const Settings& settings_;
  const AmbientReader& ambient_;
  const ProbePort& probes_;
  bool started_ = false;
  std::uint32_t last_ms_ = 0;
  AirReading air_ = {};
  bool air_known_ = false;  // since the start
  Missing new_air_;         // since the last reading, or since the start
  Channel state_[DewChannels::kCount];
};

}  // namespace upbox

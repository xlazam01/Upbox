// SPDX-License-Identifier: GPL-3.0-or-later
// What a dew strap heats, as two bodies: the strap, and the optic below it. A Dew Probe sits on one of them.
// The unit tests of the automatic mode use this too.
#pragma once

#include <algorithm>

namespace sim {

struct OpticKind {
  const char* name;
  int strap_ma;            // at 12 V
  double strap_capacity;   // J/K
  double strap_to_air;     // W/K
  double strap_to_optic;   // W/K, 0: no optic
  double optic_capacity;   // J/K
  double optic_to_air;     // W/K
  double probe_on_strap;   // 1: the probe measures only the strap, 0: only the optic
  double probe_delay;      // s
};

// Only `bare` rests on a measurement: 7.0 W (579 mA at 12.07 V) took the strap of the bench from 35 to 48 °C in 35 s
// (#344). With 12 W/m²K on 0.015 m² to a room of 22 °C, both assumed, that makes 9 J/K.
// The others are estimates, not measured: glass and cell weigh 1.3 kg behind a 100 mm lens and 4.5 kg at an 11 inch plate,
// with 0.8 to 0.9 J/gK. Each gives 10 W/m²K to the air, a strap of 18 W is larger, and the contact to the optic is 1.5 to
// 2 W/K.
constexpr OpticKind kOptics[] = {
    {"bare", 580, 9, 0.18, 0, 1, 0, 1, 5},             // the strap of the bench, in the air
    {"strap", 1500, 30, 0.2, 1.5, 1100, 0.6, 0.7, 8},  // on a 100 mm lens, the probe inside the strap
    {"lens", 1500, 30, 0.2, 1.5, 1100, 0.6, 0, 20},    // the same, the probe on the lens
    {"plate", 1500, 40, 0.4, 2, 4000, 1.5, 0, 30},     // on an 11 inch plate, the probe on it
};

class Optic {
 public:
  // An optic under a clear sky gets colder than the air: here by 2 °C, an estimate for one behind a dew shield.
  static constexpr double kSky = 2;

  Optic(const OpticKind& kind, double celsius) : kind_(kind), strap_(celsius), optic_(celsius), probe_(celsius) {}

  // `seconds` at most 1: all time constants are longer.
  void step(double seconds, double watts, double air) {
    const double across = kind_.strap_to_optic * (strap_ - optic_);
    strap_ += seconds * (watts - across - kind_.strap_to_air * (strap_ - air)) / kind_.strap_capacity;
    optic_ += seconds * (across - kind_.optic_to_air * (optic_ - air + kSky)) / kind_.optic_capacity;
    const double there = kind_.probe_on_strap * strap_ + (1 - kind_.probe_on_strap) * optic_;
    probe_ += seconds * (there - probe_) / kind_.probe_delay;
  }
  double probe() const { return std::clamp(probe_, -40.0, 125.0); }
  const OpticKind& kind() const { return kind_; }

 private:
  OpticKind kind_;
  double strap_, optic_, probe_;
};

}  // namespace sim

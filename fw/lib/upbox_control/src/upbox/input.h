// SPDX-License-Identifier: GPL-3.0-or-later
// The 12 V input of the box: its voltage and its current (FW-15), as `:63` shows them.
#pragma once

#include <cstdint>

#include "upbox/settings.h"

namespace upbox {

// Registers of the INA226 at the input, read together.
struct InputSample {
  std::int16_t shunt;  // 2.5 uV per bit
  std::uint16_t bus;   // 1.25 mV per bit, 15 bits
  std::uint32_t at_ms = 0;  // when the box began to read them; the INA226 measured them up to 1 ms before
};

// One reading of the current alone.
struct ShuntReading {
  std::int16_t value;  // as InputSample::shunt
  std::uint32_t at_ms;
};

class InputPort {
 public:
  // The last measurement, some 100 ms old at most, or older while a save keeps the bus. False if there is none: safe mode, or the INA226 does not answer.
  virtual bool input(InputSample& sample) const = 0;
  // The newest good reading of the current. While 12 V is there and the bus is free, there is one in every millisecond.
  // An older one stays, so look at its time. False if there is none.
  virtual bool shunt(ShuntReading& reading) const = 0;
  // Temperature of the inside air in 0.1 °C. False if the sensor does not answer.
  virtual bool inside_air(std::int32_t& tenths) const = 0;

 protected:
  ~InputPort() = default;
};

constexpr std::int32_t kPresentMv = 9000;  // 12 V is there. Below the lowest switch-off level of the input, 9.51 V

constexpr std::int32_t input_mv(std::uint16_t bus) { return bus * 5 / 4; }  // the product is at most 327675

struct InputCalibration {
  std::int32_t gain;  // `cal.in.gain`, 0.01 %
  std::int32_t heat;  // `cal.in.heat`, 0.001 K/A²
  std::int32_t temp;  // `cal.in.temp`, 0.1 °C
};

// Input current in mA. Only one of two parallel shunts is sensed, and warmer copper moves current away from it: the
// reading falls by 0.0122 % per kelvin (REQ-IP, open point 15), so the result is raised by as much. The copper is as
// warm as the inside air plus the heating of the current itself. `air`: 0.1 °C.
std::int32_t input_ma(std::int16_t shunt, const InputCalibration& calibration, std::int32_t air);

class InputMeter {
 public:
  InputMeter(const InputPort& port, const Settings& settings) : port_(port), settings_(settings) {}

  // False if there is no measurement. Without the inside air, the air counts as warm as the copper at calibration.
  bool read(std::int32_t& mv, std::int32_t& ma) const;
  std::int32_t current(std::int16_t shunt) const;  // in mA, with the same corrections

 private:
  const InputPort& port_;
  const Settings& settings_;
};

}  // namespace upbox

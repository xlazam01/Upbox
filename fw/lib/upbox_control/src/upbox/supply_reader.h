// SPDX-License-Identifier: GPL-3.0-or-later
// Reads the INA226 at the input again and again: is 12 V there, and how much current flows?
#pragma once

#include <cstdint>

#include "upbox/input.h"

namespace upbox {

class Ina226Port {
 public:
  enum class State : std::uint8_t { kDone, kBusy, kFailed };
  virtual void start_read(std::uint8_t reg, std::uint8_t data[2]) = 0;  // the data must stay until the end
  virtual void start_write(std::uint8_t reg, const std::uint8_t data[2]) = 0;  // the same
  virtual State state() = 0;

 protected:
  ~Ina226Port() = default;
};

class SupplyReader {
 public:
  explicit SupplyReader(Ina226Port& port) : port_(port) {}

  bool input_seen() const { return input_seen_; }  // the last voltage read was good and showed 12 V

  bool sample(InputSample& s) const {
    if (measured_) s = sample_;
    return measured_;
  }

  // The newest good reading of the current. It is read alone in every millisecond between the measurements: the Dew
  // Channels switch in whole milliseconds of the same clock, so readings further apart could show only their pulses.
  bool shunt(ShuntReading& r) const {
    if (shunt_known_) r = shunt_;
    return shunt_known_;
  }

  bool on_bus() const { return step_ != Step::kIdle; }

  // True while it uses the bus. `may_start`: nobody else is using it. The INA226 measures by itself.
  bool poll(std::uint32_t now_ms, bool may_start) {
    if (step_ == Step::kIdle) {
      if (may_start && now_ms - since_ms_ >= wait_ms_ && !configured_) {
        port_.start_write(kConfiguration, kSettings);
        step_ = Step::kConfigure;
      } else if (may_start && now_ms - since_ms_ >= wait_ms_) {
        at_ms_ = now_ms;
        read(Step::kBus, kBusVoltage);
      } else if (may_start && input_seen_ && now_ms - shunt_ms_ >= kShuntMs) {
        shunt_ms_ = now_ms;
        read(Step::kShuntAlone, kShuntVoltage);
      }
      return step_ != Step::kIdle;
    }
    const Ina226Port::State s = port_.state();
    if (s == Ina226Port::State::kBusy) return true;
    const bool ok = s == Ina226Port::State::kDone;
    if (step_ == Step::kConfigure) {
      configured_ = ok;
      since_ms_ = now_ms;
      wait_ms_ = ok ? kFirstMs : kRetryMs;
      step_ = Step::kIdle;
      return false;
    }
    const auto value = static_cast<std::uint16_t>(data_[0] << 8 | data_[1]);
    if (step_ != Step::kBus) {
      if (ok) {
        shunt_known_ = true;
        shunt_ = {static_cast<std::int16_t>(value), shunt_ms_};
      }
      if (step_ == Step::kShuntAlone) {  // a failure changes nothing else: the next measurement shows what is wrong
        step_ = Step::kIdle;
        return false;
      }
    }
    if (step_ == Step::kBus) {
      input_seen_ = ok && input_mv(value) >= kPresentMv;
      if (ok) {
        bus_ = value;
        shunt_ms_ = now_ms;
        read(Step::kShunt, kShuntVoltage);
        return true;
      }
      shunt_known_ = configured_ = false;  // it may have lost its supply
      wait_ms_ = kRetryMs;
    } else {
      // Also after a failure: input_seen() is true then, and must not get old. Clearing it instead would look like a
      // loss of 12 V to PowerOutputs.
      wait_ms_ = kPeriodMs;
    }
    measured_ = ok;
    if (ok) sample_ = {static_cast<std::int16_t>(value), bus_, at_ms_};
    since_ms_ = now_ms;
    step_ = Step::kIdle;
    return false;
  }

 private:
  static constexpr std::uint8_t kConfiguration = 0x00;
  static constexpr std::uint8_t kShuntVoltage = 0x01;
  static constexpr std::uint8_t kBusVoltage = 0x02;
  static constexpr std::uint32_t kPeriodMs = 100;
  static constexpr std::uint32_t kShuntMs = 1;
  // Shunt 332 us, then bus 140 us, again and again, without a mean (SBOS547C, 7.1.1). Both together take 0.52 ms at most,
  // so nearly every reading of the current shows a conversion that began and ended in the last millisecond.
  static constexpr std::uint8_t kSettings[2] = {0x40, 0x17};
  static constexpr std::uint32_t kFirstMs = 2;  // until both values are there
  static constexpr std::uint32_t kRetryMs = 3000;  // while the INA226 does not answer

  enum class Step : std::uint8_t { kIdle, kConfigure, kBus, kShunt, kShuntAlone };

  void read(Step step, std::uint8_t reg) {
    port_.start_read(reg, data_);
    step_ = step;
  }

  Ina226Port& port_;
  std::uint8_t data_[2] = {};
  Step step_ = Step::kIdle;
  bool configured_ = false;
  std::uint16_t bus_ = 0;
  InputSample sample_ = {};
  bool measured_ = false;
  bool input_seen_ = false;
  ShuntReading shunt_ = {};
  bool shunt_known_ = false;
  std::uint32_t shunt_ms_ = 0;  // when the last reading of the current began
  std::uint32_t since_ms_ = 0;
  std::uint32_t at_ms_ = 0;
  std::uint32_t wait_ms_ = 0;
};

}  // namespace upbox

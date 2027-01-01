// SPDX-License-Identifier: GPL-3.0-or-later
//
// UpBox firmware: a cooperative superloop with no RTOS (ADR 0001). docs/requirements/REQ-FW-firmware.md.

#ifdef UPBOX_SCAN_RATE
#include <cstdio>
#endif

#include "drivers/adc_scan.h"
#include "drivers/ambient_sensor.h"
#include "drivers/dew_channels.h"
#include "drivers/dew_probes.h"
#include "drivers/eeprom.h"
#include "drivers/expander.h"
#include "drivers/fan_pins.h"
#include "drivers/flat_panel.h"
#include "drivers/home_switches.h"
#include "drivers/input_switch.h"
#include "drivers/inside_air.h"
#include "drivers/light_sink.h"
#include "drivers/mcu_sensors.h"
#include "drivers/motor_supply.h"
#include "drivers/power_outputs.h"
#include "drivers/servo_uart.h"
#include "drivers/status_leds.h"
#include "drivers/step_timer.h"
#include "drivers/supply.h"
#include "drivers/tmc_uart.h"
#include "platform/boot.h"
#include "platform/clock.h"
#include "platform/gpio.h"
#include "platform/usb_cdc.h"
#include "platform/usbd_desc.h"
#include "upbox/control.h"
#include "upbox_version.h"

namespace {

using upbox::boot::Marker;

// An updater looks for this text in the file (docs/PROTOCOL.md). The model in `:32#` is read from it, so the
// linker keeps it and the two cannot differ.
#define UPBOX_MODEL "BASE1"
constexpr char kImageMarker[] = "UPBOX-IMG:" UPBOX_MODEL ";";
constexpr std::size_t kMarkerPrefix = sizeof "UPBOX-IMG:" - 1;

upbox::Supply supply;
upbox::InsideAirSensorPort inside_air_port;
upbox::InsideAirReader inside_air(inside_air_port);
upbox::McuSensors mcu;
upbox::AmbientSensorPort ambient_port;
upbox::AmbientReader ambient(ambient_port);

class InputSensors final : public upbox::InputPort {
 public:
  bool input(upbox::InputSample& sample) const override { return supply.sample(sample); }
  bool shunt(upbox::ShuntReading& reading) const override { return supply.shunt(reading); }
  bool inside_air(std::int32_t& tenths) const override {
    upbox::InsideAir air;
    if (!::inside_air.read(air)) return false;
    tenths = air.temperature;
    return true;
  }
};

class BaseUnit final : public upbox::Board, public upbox::HostPort {
 public:
  void start() {
    upbox_usb_serial(serial_);
    const volatile char* m = kImageMarker + kMarkerPrefix;  // volatile: read from flash, not folded away
    for (std::size_t i = 0; m[i] != ';' && i < sizeof model_ - 1; ++i) model_[i] = m[i];
  }

  void send(const char* text, std::size_t size) override { cdc_write(text, size); }

  void restart(Restart into) override {
    const std::uint32_t since = HAL_GetTick();
    while (!cdc_tx_idle() && HAL_GetTick() - since < 100) cdc_poll();
    HAL_Delay(20);  // the Host reads the answer before the port goes away
    // A run without I2C has switched nothing on there, and its own reset made all pins inputs.
    if (into == Restart::kBootloader && !upbox::boot::safe_mode_failed()) {
      if (safe_mode()) upbox::i2c::internal.start();
      upbox::expander::release_outputs();
    }
    cdc_stop();
    upbox::boot::restart(into == Restart::kBootloader);
  }

  const char* model() const override { return model_; }
#ifdef UPBOX_SCAN_RATE  // env g0b1_scanrate: `:32#` shows the measured scans per second and restarts of the scan
  const char* firmware() const override {
    static char text[32];
    std::snprintf(text, sizeof text, "%s+%lu.%lu", upbox::kFirmwareVersion,
                  static_cast<unsigned long>(upbox::adc_scan::rate(HAL_GetTick())),
                  static_cast<unsigned long>(upbox::adc_scan::failures()));
    return text;
  }
#else
  const char* firmware() const override { return upbox::kFirmwareVersion; }
#endif
  const char* serial() const override { return serial_; }
  bool power_good() const override { return supply.good(); }
  bool switched_through() const override { return supply.switched(); }
  bool crystal_ok() const override { return upbox::clock::crystal_ok(); }
  bool safe_mode() const override { return upbox::boot::safe_mode(); }
  std::uint8_t reset_flags() const override { return upbox::boot::reset_flags(); }
  std::uint8_t last_marker() const override { return upbox::boot::last_marker(); }

  bool session_begun() override { return cdc_session_begun(); }
  bool connected() const override { return cdc_connected() != 0; }
  std::size_t room() override { return cdc_tx_free(); }
  int read() override { return cdc_read(); }

 private:
  char serial_[13] = {};
  char model_[8] = {};
};

BaseUnit board;
upbox::Eeprom eeprom;
upbox::PowerOutputPins outputs;
upbox::DewChannelPins dew;
upbox::LightSink light;
upbox::ServoSupply panel_supply;
upbox::ServoUart servo;
upbox::MotorSupply motor_supply;
upbox::TmcUart motor_drivers;
upbox::StepTimer steps;
upbox::HomeSwitches home_switches;
upbox::FanPins fan;
upbox::StatusLedPins leds;
upbox::InputSwitchPin input_switch;
InputSensors input;
upbox::DewProbeInputs probes;
upbox::Control control(eeprom, outputs, dew, light, panel_supply, servo, motor_supply, motor_drivers, steps, home_switches, fan,
                       leds, input_switch, input, ambient, probes, inside_air, mcu, board, board);

// The sensors, the supplies of the light, the servo, the motors and the fan, the LEDs, and the stores of an input trip and of the positions. True while one of them
// uses the internal I2C bus. `may_start`: nobody else does.
bool poll_bus(std::uint32_t now_ms, bool may_start) {
  // Each time, because most of its work is on its own bus.
  const bool others = supply.on_bus() || inside_air.on_bus() || control.light_on_bus() || control.fan_on_bus() ||
                      control.motors_on_bus() || control.leds_on_bus() || control.trip_on_bus() ||
                      control.positions_on_bus();
  if (ambient.poll(now_ms, may_start && !others)) return true;
  if (inside_air.on_bus()) return inside_air.poll(now_ms, false);
  if (supply.on_bus()) return supply.poll(now_ms, false);
  if (control.light_on_bus()) return control.poll_light(now_ms, false);
  if (control.motors_on_bus()) return control.poll_motors(now_ms, false);
  if (control.fan_on_bus()) return control.poll_fan(now_ms, false);
  if (control.leds_on_bus()) return control.poll_leds(now_ms, false);
  if (control.positions_on_bus()) return control.poll_positions(now_ms, false);
  if (control.poll_trip(now_ms, may_start)) return true;
  if (control.poll_positions(now_ms, may_start)) return true;
  if (control.poll_light(now_ms, may_start)) return true;  // before a new measurement: a fault switches it off
  if (control.poll_motors(now_ms, may_start)) return true;
  if (control.poll_fan(now_ms, may_start)) return true;
  return supply.poll(now_ms, may_start) || inside_air.poll(now_ms, may_start) || control.poll_leds(now_ms, may_start);
}

// In safe mode the LEDs alone use the bus, and nobody does if even that run was ended by the watchdog (FW-05).
bool poll_bus_safe(std::uint32_t now_ms) {
  return !upbox::boot::safe_mode_failed() && control.poll_leds(now_ms, control.bus_idle());
}

}  // namespace

// 1 kHz, at the lowest interrupt priority. The tick of the control layer does nothing before control.start().
extern "C" void SysTick_Handler(void) {
  HAL_IncTick();
  control.tick(HAL_GetTick());
  upbox::adc_scan::poll(HAL_GetTick());  // after the trip has judged, so that no main loop makes the pause longer
}

extern "C" void TIM3_TIM4_IRQHandler(void) { control.step(); }

int main() {
  upbox::boot::enter_bootloader_if_requested();
  upbox::boot::safe_start();
  HAL_Init();

  upbox::boot::mark(Marker::kClock);
  upbox::clock::start();
  board.start();
  outputs.start_sense();
  home_switches.start();

  upbox::boot::mark(Marker::kStorage);
  if (!upbox::boot::safe_mode()) {
    upbox::i2c::internal.start();
    upbox::expander::release_outputs();
  } else if (!upbox::boot::safe_mode_failed()) {
    upbox::i2c::internal.start();
  }
  control.start();

  upbox::boot::mark(Marker::kUsb);
  cdc_start();

  while (true) {
    upbox::boot::mark(Marker::kLoopUsb);
    cdc_poll();

    upbox::boot::mark(Marker::kLoopSession);
    // One user of the internal I2C bus at a time: the others wait while a save runs, and no command starts
    // meanwhile.
    const bool bus_taken = upbox::boot::safe_mode() ? poll_bus_safe(HAL_GetTick()) : poll_bus(HAL_GetTick(), control.bus_idle());
    control.poll(HAL_GetTick(), !bus_taken);

#ifdef UPBOX_SCAN_RATE
    upbox::adc_scan::rate(HAL_GetTick());
#endif

#ifdef UPBOX_HANG_AFTER_MS  // env g0b1_hang: one watchdog reset, to test what survives it
#ifdef UPBOX_HANG_IN_SAFE_MODE  // env g0b1_hang_safe: also the runs after that
    while (HAL_GetTick() > UPBOX_HANG_AFTER_MS) {
    }
#else
    while (!upbox::boot::safe_mode() && HAL_GetTick() > UPBOX_HANG_AFTER_MS) {
    }
#endif
#endif

    upbox::boot::mark(Marker::kIdle);
    upbox::boot::feed_watchdog();
  }
}

// SPDX-License-Identifier: GPL-3.0-or-later
//
// UpBox simulator: the firmware's control layer (fw/lib/upbox_control) on simulated parts, over TCP. README.md.

#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <optional>
#include <string>

#include "file_eeprom.h"
#include "tcp_port.h"
#include "upbox/control.h"
#include "upbox_version.h"

namespace {

constexpr std::uint16_t kDefaultPort = 8732;

// What a real box reports in `:46#` (docs/PROTOCOL.md).
constexpr std::uint8_t kPowerOnReset = 0x0C;
constexpr std::uint8_t kSoftwareReset = 0x14;
constexpr std::uint8_t kMarkerCommands = 6;

class SimBoard final : public upbox::Board {
 public:
  explicit SimBoard(sim::TcpPort& port) : port_(port) {}

  void send(const char* text, std::size_t size) override { port_.write(text, size); }

  void restart(Restart into) override {
    if (into == Restart::kBootloader) std::puts("bootloader: not simulated, the same firmware starts again");
    port_.hang_up();
    reset_flags_ = kSoftwareReset;
    last_marker_ = kMarkerCommands;
    restarted_ = true;
  }

  // True once after restart(), which returns here but never on the box.
  bool restarted() {
    const bool r = restarted_;
    restarted_ = false;
    return r;
  }

  const char* model() const override { return "BASE1"; }
  const char* firmware() const override { return upbox::kFirmwareVersion; }
  const char* serial() const override { return "51AB00000001"; }
  bool power_good() const override { return true; }
  bool crystal_ok() const override { return true; }
  bool safe_mode() const override { return false; }
  std::uint8_t reset_flags() const override { return reset_flags_; }
  std::uint8_t last_marker() const override { return last_marker_; }

 private:
  sim::TcpPort& port_;
  std::uint8_t reset_flags_ = kPowerOnReset;
  std::uint8_t last_marker_ = 0;
  bool restarted_ = false;
};

// The switches of the Power Outputs. They remember their state until the program ends, like the box until it loses
// power. Each has a fixed load.
class SimOutputs final : public upbox::PowerOutputPort {
 public:
  void write(std::uint8_t on) override { on_ = on; }
  bool remembered(std::uint8_t& on) const override {
    if (on_) on = *on_;
    return on_.has_value();
  }
  bool sense_uv(int output, std::int32_t& uv) const override {
    uv = kLoadMa[output - 1] * 15000 / 148;  // the inverse of upbox::load_ma
    return true;
  }

 private:
  static constexpr std::int32_t kLoadMa[upbox::PowerOutputs::kCount] = {1500, 800, 300};
  std::optional<std::uint8_t> on_;
};

std::uint32_t now_ms() {
  static const auto start = std::chrono::steady_clock::now();
  const auto passed = std::chrono::steady_clock::now() - start;
  return static_cast<std::uint32_t>(std::chrono::duration_cast<std::chrono::milliseconds>(passed).count());
}

int usage(const char* program) {
  std::fprintf(stderr,
               "usage: %s [--port N] [--eeprom FILE]\n"
               "  --port N       TCP port on 127.0.0.1 and ::1, 0 picks a free one (default %u)\n"
               "  --eeprom FILE  keep the stored settings in FILE; without it they are lost at the end\n",
               program, static_cast<unsigned>(kDefaultPort));
  return 2;
}

}  // namespace

int main(int argc, char** argv) {
  long port_number = kDefaultPort;
  const char* eeprom_file = nullptr;
  for (int i = 1; i < argc; i += 2) {
    if (i + 1 == argc) return usage(argv[0]);
    if (std::strcmp(argv[i], "--port") == 0) {
      char* end;
      port_number = std::strtol(argv[i + 1], &end, 10);
      if (*argv[i + 1] == '\0' || *end != '\0' || port_number < 0 || port_number > 65535) return usage(argv[0]);
    } else if (std::strcmp(argv[i], "--eeprom") == 0) {
      eeprom_file = argv[i + 1];
    } else {
      return usage(argv[0]);
    }
  }

  sim::FileEeprom eeprom;
  std::string error;
  if (eeprom_file != nullptr && !eeprom.open(eeprom_file, error)) {
    std::fprintf(stderr, "%s\n", error.c_str());
    return 1;
  }
  sim::TcpPort port;
  if (!port.listen(static_cast<std::uint16_t>(port_number))) {
    std::fprintf(stderr, "%s\n", port.error().c_str());
    return 1;
  }

  // Tests read this line to learn the port.
  std::printf("UpBox simulator on socket://127.0.0.1:%u", static_cast<unsigned>(port.port()));
  if (port.has_ipv6()) std::printf(" and socket://[::1]:%u", static_cast<unsigned>(port.port()));
  std::puts("");
  std::fflush(stdout);

  SimBoard board(port);
  SimOutputs outputs;
  std::optional<upbox::Control> control;
  while (true) {
    control.emplace(eeprom, outputs, port, board);  // a restart keeps only the EEPROM and the outputs
    control->start();
    while (!board.restarted()) {
      port.exchange(control->bus_idle() ? 1 : 0);  // a save goes on without waiting for the Host
      control->poll(now_ms(), true);
    }
    std::fflush(stdout);
  }
}

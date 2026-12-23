// SPDX-License-Identifier: GPL-3.0-or-later
//
// UpBox simulator: the firmware's control layer (fw/lib/upbox_control) on simulated parts, over TCP. README.md.

#include <algorithm>
#include <chrono>
#include <cstdio>
#include <cstdlib>
#include <cstring>
#include <iostream>
#include <mutex>
#include <optional>
#include <string>
#include <thread>
#include <vector>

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

std::uint32_t now_ms() {
  static const auto start = std::chrono::steady_clock::now();
  const auto passed = std::chrono::steady_clock::now() - start;
  return static_cast<std::uint32_t>(std::chrono::duration_cast<std::chrono::milliseconds>(passed).count());
}

// The switches of the Power Outputs, with a load on each. What they remember lasts until the program ends, like in
// the box until it loses power. A shorted switch latches itself off and signals a fault, as a BTS7008 does, until its
// input was low for 100 ms.
class SimOutputs final : public upbox::PowerOutputPort {
 public:
  static constexpr int kCount = upbox::PowerOutputs::kCount;
  static constexpr std::int32_t kMaxMa = 50000;  // below the 57 A where the switch may protect itself

  void write(std::uint8_t on) override {
    for (int i = 0; i < kCount; ++i) {
      Switch& s = switches_[i];
      const bool now_on = (on >> i & 1) != 0;
      if (s.on && !now_on) s.off_since_ms = now_ms();
      if (!s.on && now_on && now_ms() - s.off_since_ms >= 100) s.latched = false;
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
    uv = s.latched ? kClampUv : std::min(s.load_ma * 15000 / 148, kClampUv);  // the inverse of upbox::load_ma
    return true;
  }
  bool sense_now_uv(int output, std::int32_t& uv) const override { return sense_uv(output, uv); }
  bool sense_peak_uv(int output, std::int32_t& uv) const override { return sense_uv(output, uv); }  // steady loads
  void lock() override {}  // tick() runs in the same loop
  void unlock() override {}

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
  Switch switches_[kCount] = {{1500}, {800}, {300}};
  std::optional<std::uint16_t> memory_;
};

// Lines on standard input. A thread waits for them, and the main loop takes them.
class Console {
 public:
  void start() {
    std::thread([this] {
      for (std::string line; std::getline(std::cin, line);) {
        const std::lock_guard<std::mutex> guard(mutex_);
        lines_.push_back(line);
      }
    }).detach();
  }
  std::vector<std::string> take() {
    const std::lock_guard<std::mutex> guard(mutex_);
    return std::move(lines_);
  }

 private:
  std::mutex mutex_;
  std::vector<std::string> lines_;
};

// `load <output> <mA>` or `short <output>`.
bool run_line(const std::string& line, SimOutputs& outputs) {
  int output, ma, used = 0;
  const auto complete = [&] { return used > 0 && line.find_first_not_of(" \r", used) == std::string::npos; };
  const auto exists = [&] { return output >= 1 && output <= SimOutputs::kCount; };
  if (std::sscanf(line.c_str(), "load %d %d%n", &output, &ma, &used) == 2 && complete()) {
    if (!exists() || ma < 0 || ma > SimOutputs::kMaxMa) return false;
    outputs.load(output, ma);
    return true;
  }
  used = 0;
  if (std::sscanf(line.c_str(), "short %d%n", &output, &used) == 1 && complete()) {
    if (!exists()) return false;
    outputs.short_circuit(output);
    return true;
  }
  return false;
}

int usage(const char* program) {
  std::fprintf(stderr,
               "usage: %s [--port N] [--eeprom FILE]\n"
               "  --port N       TCP port on 127.0.0.1 and ::1, 0 picks a free one (default %u)\n"
               "  --eeprom FILE  keep the stored settings in FILE; without it they are lost at the end\n"
               "Lines on standard input: load <output> <mA>, short <output>\n",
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
  static Console console;  // its thread runs until the program ends
  console.start();
  std::optional<upbox::Control> control;
  while (true) {
    control.emplace(eeprom, outputs, port, board);  // a restart keeps only the EEPROM and the outputs
    control->start();
    while (!board.restarted()) {
      port.exchange(control->bus_idle() ? 1 : 0);  // a save goes on without waiting for the Host
      for (const std::string& line : console.take()) {
        if (!run_line(line, outputs)) std::fprintf(stderr, "not understood: %s\n", line.c_str());
      }
      control->tick(now_ms());
      control->poll(now_ms(), true);
    }
    std::fflush(stdout);
  }
}

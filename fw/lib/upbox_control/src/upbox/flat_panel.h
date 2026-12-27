// SPDX-License-Identifier: GPL-3.0-or-later
// The Flat Panel Port without its light: the supply that the light and the servo share, its eFuse, and the servo on its
// bus (REQ-FP, FW-38, FW-43). The cover does not move yet (#355): what there is for the servo is a test that pings it.
#pragma once

#include <cstdint>

#include "upbox/frame.h"
#include "upbox/input.h"
#include "upbox/light_output.h"
#include "upbox/servo_bus.h"
#include "upbox/settings.h"

namespace upbox {

// The share of the servo in the supply: that of the light is LightPort::switch_supply(), and the supply is on while one
// of them wants it. Each call starts a transfer over the internal I2C bus.
class PanelSupplyPort {
 public:
  enum class State : std::uint8_t { kDone, kBusy, kFailed };
  virtual void switch_on(bool on) = 0;
  virtual void read_fault() = 0;
  virtual State state() = 0;       // of that
  virtual bool fault() const = 0;  // the eFuse signalled one at the last read_fault()

 protected:
  ~PanelSupplyPort() = default;
};

class FlatPanel {
 public:
  enum class Test : std::uint8_t { kNone = 0, kRunning = 1, kDone = 2, kSilent = 3, kBroken = 4 };  // `:87#`
  struct Reading {
    Test test;
    std::int32_t sent, answered;
    bool known;           // the servo has answered since the start of the box
    std::uint8_t status;  // its last answer
  };
  static constexpr std::int32_t kMostPings = 1000;

  FlatPanel(PanelSupplyPort& supply, ServoPort& servo, LightOutput& light, const Settings& settings, const InputPort& input)
      : supply_(supply), bus_(servo), light_(light), settings_(settings), input_(input) {}

  // Once, after the settings were read. In safe mode they were not, and the port stays off (FW-05).
  void start(bool safe) { safe_ = safe; }

  // The main loop calls both all the time. `powered`: 12 V is there. poll() is true while it uses the internal I2C bus.
  // `may_start`: nobody else does.
  void regulate(std::uint32_t now_ms, bool powered);
  bool poll(std::uint32_t now_ms, bool may_start);
  bool on_bus() const { return transfer_ != Transfer::kNone; }

  // Pings the servo until it has answered so often, or not at all.
  protocol::Error test(std::int32_t pings, bool powered);
  Reading read() const { return {test_, sent_, answered_, known_, status_}; }
  bool supply_faulty() const { return supply_fault_; }
  bool servo_faulty() const { return silent_ || error_; }
  void clear();  // the faults
  void stop();   // the test: before a restart, and when `fp.fitted` is set to 0

 private:
  enum class Transfer : std::uint8_t { kNone, kOn, kOff, kFault };

  // The servo has its supply so long before the first packet. Assumed: its start was never measured (#354).
  static constexpr std::uint32_t kStartMs = 1000;
  // A test ends after so long with supply: LED- on ground does not show while the light is off, and would light the LEDs
  // past the sink. 1000 pings take 6 to 7 s, but a servo that answers one packet in three would take minutes. It also
  // ends when the supply did not come on so long after the command: the I/O expander does not answer.
  static constexpr std::uint32_t kMostMs = 8000;
  // The eFuse signals a fault for 110 ms or longer, then tries again by itself. Also a reverse current, while the
  // capacitors behind it are fuller than 12 V: that is over between two reads.
  static constexpr std::uint32_t kFaultReadMs = 50;
  static constexpr int kFaultReads = 2;           // in a row (FW-38)
  static constexpr std::uint32_t kConfirmMs = 150;  // a loss of 12 V shows up to 100 ms late
  static constexpr std::uint32_t kRetryMs = 100;  // when the I/O expander did not answer

  bool running() const { return test_ == Test::kRunning; }
  bool wanted() const { return running() && !supply_fault_ && !doubt_; }
  bool powered_after(std::uint32_t event_ms) const;
  void finish(std::uint32_t now_ms);

  PanelSupplyPort& supply_;
  ServoBus bus_;
  LightOutput& light_;
  const Settings& settings_;
  const InputPort& input_;
  bool safe_ = false;

  Transfer transfer_ = Transfer::kNone;
  bool on_ = false;
  bool unknown_ = false;            // the last switching failed
  std::uint32_t since_ms_ = 0;      // the last switching
  std::uint32_t off_ms_ = 0;        // the servo had no supply then
  std::uint32_t fault_read_ms_ = 0;
  int faults_seen_ = 0;             // in a row
  bool doubt_ = false;              // the eFuse signalled: a fault, or 12 V went away
  std::uint32_t doubt_ms_ = 0;

  Test test_ = Test::kNone;
  bool new_ = false;            // regulate() has not seen this test yet
  std::uint32_t asked_ms_ = 0;  // it began then
  std::int32_t wanted_ = 0, sent_ = 0, answered_ = 0;
  bool known_ = false;
  std::uint8_t status_ = 0;

  // Kept until clear() or a start of the box.
  bool supply_fault_ = false;
  bool silent_ = false;  // the bus has stopped, and 12 V was there
  bool error_ = false;   // an answer reported one
};

}  // namespace upbox

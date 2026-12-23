// SPDX-License-Identifier: GPL-3.0-or-later
// The Host's session: reads bytes, runs commands, answers each one (docs/PROTOCOL.md).
#pragma once

#include <cstddef>
#include <cstdint>

#include "upbox/frame.h"
#include "upbox/power_outputs.h"
#include "upbox/settings.h"
#include "upbox/settings_store.h"

namespace upbox {

// What the session needs from the board around it.
class Board {
 public:
  enum class Restart : std::uint8_t { kFirmware, kBootloader };

  virtual void send(const char* text, std::size_t size) = 0;
  virtual void restart(Restart into) = 0;  // sends what is queued first
  virtual const char* model() const = 0;
  virtual const char* firmware() const = 0;
  virtual const char* serial() const = 0;
  virtual bool power_good() const = 0;     // 12 V present and switched through
  virtual bool crystal_ok() const = 0;
  virtual bool safe_mode() const = 0;      // started without the I2C devices (FW-05)
  virtual std::uint8_t reset_flags() const = 0;
  virtual std::uint8_t last_marker() const = 0;

 protected:
  ~Board() = default;
};

// One answer line, built without heap or printf.
class Reply {
 public:
  Reply& text(const char* s);
  Reply& number(std::int32_t v);
  Reply& hex(std::uint32_t v);
  Reply& comma() { return text(","); }
  const char* data() const { return buffer_; }
  std::size_t size() const { return size_; }

 private:
  char buffer_[160];
  std::size_t size_ = 0;
};

class Session {
 public:
  Session(Settings& settings, SettingsStore& store, PowerOutputs& outputs, Board& board)
      : settings_(settings), store_(store), outputs_(outputs), board_(board) {}

  // A Host opened the port or changed its settings, or the cable went: lock until the next identify.
  void port_opened();

  // Feed bytes only while ready(): a command that is still working has not been answered yet.
  bool ready() const { return !saving_; }
  void feed(std::uint8_t byte);
  void poll(std::uint32_t now_ms);

 private:
  using Error = protocol::Error;

  void run(int number, const char* params);
  void answer(const Reply& reply);
  void answer(Error error);  // kNone: OK
  void describe(const char* params);
  void get(const char* key);
  Error set(const char* params);
  Error clear_error(const char* params);
  void power_outputs();
  Error switch_output(const char* params);
  bool outputs_powered() const;
  std::uint32_t flags() const;

  Settings& settings_;
  SettingsStore& store_;
  PowerOutputs& outputs_;
  Board& board_;
  protocol::FrameParser parser_;
  bool identified_ = false;
  bool saving_ = false;
  bool answer_save_ = false;
  bool unsaved_ = false;
  Error sticky_ = Error::kNone;
  const char* refused_ = "";  // `:58#`
};

}  // namespace upbox

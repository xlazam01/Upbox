// SPDX-License-Identifier: GPL-3.0-or-later
// A pseudo terminal that looks like the serial port of the box. Linux only: elsewhere create() fails.
#pragma once

#include <cstddef>
#include <string>

#ifdef __linux__
#include <termios.h>
#endif

namespace sim {

class Pty {
 public:
  Pty() = default;
  ~Pty() { remove(); }
  Pty(const Pty&) = delete;
  Pty& operator=(const Pty&) = delete;

  // Makes the terminal, and `link` as a symbolic link to it. False with a message in `error`, also if the link
  // belongs to a terminal that still exists.
  bool create(const std::string& link, std::string& error);
  // The port disappears: whoever has it open sees that it hung up.
  void remove();
  bool exists() const { return master_ >= 0; }

  int master() const { return master_; }  // readable or writable for the Host's bytes, while it is open
  int events() const { return events_; }  // readable when a Host opened it

  // True once after a Host opened it. Such a call sees every opening that came before the bytes already read.
  bool opened();
  // True once after a Host changed the speed or the format.
  bool settings_changed();

  // Drops the answers that no Host has read, and with `input` also what came from the Host.
  void drop_unread(bool input);

  // As read() and write(): -1 with errno. A closed port reads as an error.
  long read(char* data, std::size_t size);
  long write(const char* data, std::size_t size);

 private:
  int master_ = -1;
  int events_ = -1;
  std::string link_;
  std::string name_;  // of the terminal, which the link points to
#ifdef __linux__
  termios settings_{};
#endif
};

}  // namespace sim

// SPDX-License-Identifier: GPL-3.0-or-later
// The USB port of the box as a TCP server on loopback, on Linux also as a pseudo terminal. One Host at a time, as on
// a serial port.
#pragma once

#include <chrono>
#include <cstddef>
#include <cstdint>
#include <string>

#ifdef _WIN32
#include <winsock2.h>
#endif

#include "pty.h"
#include "upbox/control.h"

namespace sim {

#ifdef _WIN32
using Socket = SOCKET;
#else
using Socket = int;
#endif

class TcpPort final : public upbox::HostPort {
 public:
  TcpPort();
  ~TcpPort();
  TcpPort(const TcpPort&) = delete;
  TcpPort& operator=(const TcpPort&) = delete;

  // On 127.0.0.1 and ::1. Port 0 picks a free one. False with a message in error().
  bool listen(std::uint16_t port);
  std::uint16_t port() const { return port_; }
  bool has_ipv6() const;
  // The port also as a terminal at the path `link`. A Host that opens it takes the port from one on TCP.
  bool add_pty(const std::string& link);
  const std::string& error() const { return error_; }

  // Moves bytes and connections, sleeping up to `ms` while there is nothing to do.
  void exchange(int ms);

  // The box leaves the bus: sends what is queued, then hangs up.
  void hang_up();

  // The cable. While it is out, a TCP connection is closed at once and the terminal is gone.
  void unplug();
  void replug();
  bool plugged() const { return plugged_; }

  void write(const char* text, std::size_t size);

  bool session_begun() override;
  bool connected() const override;
  std::size_t room() override { return kSendSize - unsent_.size(); }
  int read() override;

 private:
  static constexpr std::size_t kSendSize = 1024;

  Socket open_listener(int family, std::uint16_t port, bool& in_use);
  void adopt(Socket s);
  void drop();
  void check_pty();
  void open_pty();
  bool send_unsent();
  void receive();
  void accept_from(Socket listener);

  Socket listeners_[2];
  Socket host_;
  Socket next_;  // connected while the port was taken: gets it if the Host before leaves at once
  std::chrono::steady_clock::time_point next_since_;
  std::uint16_t port_ = 0;
  Pty pty_;
  std::string pty_link_;
  bool on_pty_ = false;  // host_ is the terminal
  bool behind_ = false;  // the last read did not take everything
  bool plugged_ = true;
  bool begun_ = false;
  std::string unsent_;
  char received_[64];
  std::size_t received_size_ = 0;
  std::size_t received_at_ = 0;
  std::string error_;
};

}  // namespace sim

// SPDX-License-Identifier: GPL-3.0-or-later
#include "tcp_port.h"

#include <cstdio>
#include <cstring>
#include <thread>

#ifdef _WIN32
#include <ws2tcpip.h>
#else
#include <arpa/inet.h>
#include <fcntl.h>
#include <netinet/in.h>
#include <netinet/tcp.h>
#include <sys/select.h>
#include <sys/socket.h>
#include <unistd.h>

#include <cerrno>
#endif

namespace sim {

namespace {

using Clock = std::chrono::steady_clock;

// A Host that closes and opens again may connect before its old connection is seen to end.
constexpr auto kTakeOver = std::chrono::milliseconds(500);

#ifdef _WIN32
constexpr Socket kNone = INVALID_SOCKET;
constexpr int kSendFlags = 0;
constexpr int kEndOfSending = SD_SEND;
int last_error() { return WSAGetLastError(); }
bool would_block() { return last_error() == WSAEWOULDBLOCK; }
bool address_in_use() { return last_error() == WSAEADDRINUSE || last_error() == WSAEACCES; }
void close_socket(Socket s) { closesocket(s); }
void set_non_blocking(Socket s) {
  u_long on = 1;
  ioctlsocket(s, FIONBIO, &on);
}
#else
constexpr Socket kNone = -1;
constexpr int kSendFlags = MSG_NOSIGNAL;
constexpr int kEndOfSending = SHUT_WR;
int last_error() { return errno; }
bool would_block() { return errno == EAGAIN || errno == EWOULDBLOCK || errno == EINTR; }
bool address_in_use() { return errno == EADDRINUSE; }
void close_socket(Socket s) { ::close(s); }
void set_non_blocking(Socket s) { fcntl(s, F_SETFL, fcntl(s, F_GETFL, 0) | O_NONBLOCK); }
#endif

void set_option(Socket s, int level, int name, int value) {
  setsockopt(s, level, name, reinterpret_cast<const char*>(&value), sizeof value);
}

bool wait_readable(Socket s, int ms) {
  fd_set set;
  FD_ZERO(&set);
  FD_SET(s, &set);
  timeval timeout{ms / 1000, ms % 1000 * 1000};
  return select(static_cast<int>(s) + 1, &set, nullptr, nullptr, &timeout) > 0;
}

}  // namespace

TcpPort::TcpPort() : listeners_{kNone, kNone}, host_(kNone), next_(kNone) {
#ifdef _WIN32
  WSADATA data;
  WSAStartup(MAKEWORD(2, 2), &data);
#endif
}

TcpPort::~TcpPort() {
  for (Socket s : {listeners_[0], listeners_[1], host_, next_}) {
    if (s != kNone) close_socket(s);
  }
#ifdef _WIN32
  WSACleanup();
#endif
}

Socket TcpPort::open_listener(int family, std::uint16_t port, bool& in_use) {
  in_use = false;
  const Socket s = socket(family, SOCK_STREAM, IPPROTO_TCP);
  if (s == kNone) return kNone;
#ifdef _WIN32
  set_option(s, SOL_SOCKET, SO_EXCLUSIVEADDRUSE, 1);  // else a second simulator could share the port
#else
  set_option(s, SOL_SOCKET, SO_REUSEADDR, 1);  // bind again right after a restart
#endif
  // Small buffers, as on the box: a Host that never reads is soon stopped. Connections inherit them.
  set_option(s, SOL_SOCKET, SO_SNDBUF, 4096);
  set_option(s, SOL_SOCKET, SO_RCVBUF, 4096);

  sockaddr_storage address{};
  socklen_t size;
  if (family == AF_INET) {
    auto& a = reinterpret_cast<sockaddr_in&>(address);
    a.sin_family = AF_INET;
    a.sin_port = htons(port);
    a.sin_addr.s_addr = htonl(INADDR_LOOPBACK);
    size = sizeof a;
  } else {
    set_option(s, IPPROTO_IPV6, IPV6_V6ONLY, 1);
    auto& a = reinterpret_cast<sockaddr_in6&>(address);
    a.sin6_family = AF_INET6;
    a.sin6_port = htons(port);
    a.sin6_addr = in6addr_loopback;
    size = sizeof a;
  }
  if (bind(s, reinterpret_cast<sockaddr*>(&address), size) != 0 || ::listen(s, 4) != 0) {
    in_use = address_in_use();
    error_ = "cannot listen on port " + std::to_string(port) + (in_use ? ": it is in use" : ": error ") +
             (in_use ? "" : std::to_string(last_error()));
    close_socket(s);
    return kNone;
  }
  set_non_blocking(s);
  return s;
}

bool TcpPort::listen(std::uint16_t port) {
  // A free port on 127.0.0.1 can be taken on ::1, so a picked one gets a few tries.
  for (int attempt = 0; attempt < 10; ++attempt) {
    bool in_use;
    listeners_[0] = open_listener(AF_INET, port, in_use);
    if (listeners_[0] == kNone) return false;
    sockaddr_in bound{};
    socklen_t size = sizeof bound;
    getsockname(listeners_[0], reinterpret_cast<sockaddr*>(&bound), &size);
    port_ = ntohs(bound.sin_port);

    listeners_[1] = open_listener(AF_INET6, port_, in_use);
    if (listeners_[1] != kNone || !in_use) return true;  // a PC without IPv6 is fine
    close_socket(listeners_[0]);
    listeners_[0] = kNone;
    if (port != 0) return false;
  }
  return false;
}

bool TcpPort::has_ipv6() const { return listeners_[1] != kNone; }

bool TcpPort::add_pty(const std::string& link) {
  pty_link_ = link;
  return pty_.create(link, error_);
}

void TcpPort::open_pty() {
  if (!pty_link_.empty() && !pty_.create(pty_link_, error_)) std::fprintf(stderr, "%s\n", error_.c_str());
}

void TcpPort::adopt(Socket s) {
  host_ = s;
  begun_ = true;
  unsent_.clear();
  received_size_ = received_at_ = 0;
}

void TcpPort::drop() {
  if (!on_pty_) close_socket(host_);
  on_pty_ = false;
  host_ = kNone;
  unsent_.clear();
  received_size_ = received_at_ = 0;
  if (next_ != kNone) {
    adopt(next_);
    next_ = kNone;
  }
}

void TcpPort::accept_from(Socket listener) {
  const Socket s = accept(listener, nullptr, nullptr);
  if (s == kNone) return;
  if (!plugged_) return close_socket(s);
  set_non_blocking(s);
  set_option(s, IPPROTO_TCP, TCP_NODELAY, 1);
  if (host_ == kNone) {
    adopt(s);
  } else {
    next_ = s;
    next_since_ = Clock::now();
  }
}

// A Host opened the terminal, or changed its settings: both lock the session. Called after the read: bytes of
// that Host can be in it already, never without this event. If everything older was read before, they are kept.
// If not, nobody can tell them apart, and all is dropped.
void TcpPort::check_pty() {
  const bool opened = pty_.opened();
  const bool changed = pty_.settings_changed();
  if (!opened && !(changed && on_pty_)) return;
  const bool other = host_ != kNone && !on_pty_;
  if (other) close_socket(host_);
  const bool drop_input = on_pty_ && behind_;
  pty_.drop_unread(drop_input);
  host_ = static_cast<Socket>(pty_.master());
  on_pty_ = true;
  begun_ = true;
  unsent_.clear();
  if (other || drop_input) received_size_ = received_at_ = 0;
  behind_ = false;
}

bool TcpPort::send_unsent() {
  while (!unsent_.empty()) {
    const long n = on_pty_ ? pty_.write(unsent_.data(), unsent_.size())
                           : static_cast<long>(send(host_, unsent_.data(), static_cast<int>(unsent_.size()), kSendFlags));
    if (n < 0) return would_block();
    unsent_.erase(0, static_cast<std::size_t>(n));
  }
  return true;
}

void TcpPort::receive() {
  const long n = on_pty_ ? pty_.read(received_, sizeof received_)
                         : static_cast<long>(recv(host_, received_, sizeof received_, 0));
  if (n > 0) {
    received_at_ = 0;
    received_size_ = static_cast<std::size_t>(n);
  } else if (n == 0 || !would_block()) {
    drop();
  }
}

void TcpPort::exchange(int ms) {
  if (next_ != kNone && Clock::now() - next_since_ > kTakeOver) {
    close_socket(next_);  // the port is taken
    next_ = kNone;
  }

  fd_set readable, writable;
  FD_ZERO(&readable);
  FD_ZERO(&writable);
  Socket highest = 0;
  const auto watch = [&highest](Socket s, fd_set& set) {
    FD_SET(s, &set);
    if (s > highest) highest = s;
  };
  const bool wants_input = host_ != kNone && received_at_ == received_size_;
  if (wants_input) watch(host_, readable);
  if (!unsent_.empty()) watch(host_, writable);
  if (pty_.exists()) watch(static_cast<Socket>(pty_.events()), readable);
  if (next_ == kNone) {
    for (Socket s : listeners_) {
      if (s != kNone) watch(s, readable);
    }
  }
  timeval timeout{ms / 1000, ms % 1000 * 1000};
  // Winsock refuses a select with nothing to watch; the listeners are left out only while `next_` waits.
  if (select(static_cast<int>(highest) + 1, &readable, &writable, nullptr, &timeout) <= 0) {
    behind_ = !wants_input;
    check_pty();
    return;
  }

  bool arrived[2];
  for (int i = 0; i < 2; ++i) arrived[i] = listeners_[i] != kNone && FD_ISSET(listeners_[i], &readable);
  if (host_ != kNone && FD_ISSET(host_, &writable) && !send_unsent()) {
    drop();
  } else if (wants_input && FD_ISSET(host_, &readable)) {
    receive();
  }
  behind_ = !wants_input || (received_at_ == 0 && received_size_ == sizeof received_);
  check_pty();
  for (int i = 0; i < 2; ++i) {
    if (arrived[i] && next_ == kNone) accept_from(listeners_[i]);
  }
}

void TcpPort::unplug() {
  if (next_ != kNone) close_socket(next_);
  next_ = kNone;
  if (host_ != kNone) drop();
  pty_.remove();
  plugged_ = false;
}

void TcpPort::replug() {
  if (plugged_) return;
  plugged_ = true;
  open_pty();
}

void TcpPort::hang_up() {
  const auto until = Clock::now() + std::chrono::milliseconds(100);
  if (host_ != kNone) {
    while (send_unsent() && !unsent_.empty() && Clock::now() < until) wait_readable(host_, 1);
  }
  const bool on_pty = on_pty_;
  if (pty_.exists()) {  // the port goes away and comes back, also for a Host that only has it open
    std::this_thread::sleep_for(std::chrono::milliseconds(20));  // as the box: the Host reads the answer first
    if (on_pty) drop();
    pty_.remove();
    open_pty();
  }
  if (host_ == kNone || on_pty) return;
  // Unread input at close would reset the connection and could take the last answer with it.
  shutdown(host_, kEndOfSending);
  while (Clock::now() < until && wait_readable(host_, 20)) {
    char rest[256];
    if (recv(host_, rest, sizeof rest, 0) <= 0) break;
  }
  drop();
}

void TcpPort::write(const char* text, std::size_t size) {
  if (host_ == kNone || size > room()) return;
  unsent_.append(text, size);
  if (!send_unsent()) drop();
}

bool TcpPort::session_begun() {
  const bool begun = begun_;
  begun_ = false;
  return begun;
}

bool TcpPort::connected() const { return host_ != kNone; }

int TcpPort::read() {
  if (received_at_ == received_size_) return -1;
  return static_cast<unsigned char>(received_[received_at_++]);
}

}  // namespace sim

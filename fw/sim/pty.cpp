// SPDX-License-Identifier: GPL-3.0-or-later
#include "pty.h"

#ifdef __linux__

#include <fcntl.h>
#include <stdlib.h>
#include <sys/inotify.h>
#include <unistd.h>

#include <cerrno>
#include <cstring>

namespace sim {

namespace {

constexpr char kTerminals[] = "/dev/pts/";

// Removes a link that a killed simulator left. Anything else at that path is not ours.
bool clear_link(const std::string& link) {
  char target[64];
  const ssize_t n = readlink(link.c_str(), target, sizeof target);
  if (n < 0) return errno == ENOENT;
  const std::size_t prefix = sizeof kTerminals - 1;
  if (static_cast<std::size_t>(n) < prefix || std::strncmp(target, kTerminals, prefix) != 0) return false;
  return unlink(link.c_str()) == 0;
}

}  // namespace

bool Pty::create(const std::string& link, std::string& error) {
  if (!clear_link(link)) {
    error = link + " exists and is not a link to a terminal";
    return false;
  }
  char name[64];
  master_ = posix_openpt(O_RDWR | O_NOCTTY | O_NONBLOCK | O_CLOEXEC);
  events_ = inotify_init1(IN_NONBLOCK | IN_CLOEXEC);
  bool ok = master_ >= 0 && events_ >= 0 && grantpt(master_) == 0 && unlockpt(master_) == 0 &&
            ptsname_r(master_, name, sizeof name) == 0 && tcgetattr(master_, &settings_) == 0;
  if (ok) {
    cfmakeraw(&settings_);  // no echo and no line editing, whatever the Host sets later
    cfsetspeed(&settings_, B115200);
    ok = tcsetattr(master_, TCSANOW, &settings_) == 0 && tcgetattr(master_, &settings_) == 0 &&
         inotify_add_watch(events_, name, IN_OPEN) >= 0 && symlink(name, link.c_str()) == 0;
  }
  if (!ok) {
    error = "cannot make a terminal at " + link + ": " + std::strerror(errno);
    remove();
    return false;
  }
  link_ = link;
  return true;
}

void Pty::remove() {
  if (!link_.empty()) clear_link(link_);
  link_.clear();
  if (events_ >= 0) close(events_);
  if (master_ >= 0) close(master_);
  events_ = master_ = -1;
}

bool Pty::opened() {
  if (events_ < 0) return false;
  bool any = false;
  alignas(inotify_event) char events[1024];
  while (::read(events_, events, sizeof events) > 0) any = true;
  return any;
}

bool Pty::settings_changed() {
  termios now;
  if (master_ < 0 || tcgetattr(master_, &now) != 0) return false;
  constexpr tcflag_t kFormat = CSIZE | CSTOPB | PARENB | PARODD;
  const bool changed = cfgetospeed(&now) != cfgetospeed(&settings_) ||
                       (now.c_cflag & kFormat) != (settings_.c_cflag & kFormat);
  settings_ = now;
  return changed;
}

void Pty::drop_unread(bool input) { tcflush(master_, input ? TCIOFLUSH : TCOFLUSH); }

long Pty::read(char* data, std::size_t size) { return ::read(master_, data, size); }
long Pty::write(const char* data, std::size_t size) { return ::write(master_, data, size); }

}  // namespace sim

#else

namespace sim {

bool Pty::create(const std::string&, std::string& error) {
  error = "a pseudo terminal needs Linux";
  return false;
}
void Pty::remove() {}
bool Pty::opened() { return false; }
bool Pty::settings_changed() { return false; }
void Pty::drop_unread(bool) {}
long Pty::read(char*, std::size_t) { return -1; }
long Pty::write(const char*, std::size_t) { return -1; }

}  // namespace sim

#endif

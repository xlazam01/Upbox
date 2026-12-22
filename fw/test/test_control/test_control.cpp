// SPDX-License-Identifier: GPL-3.0-or-later
// The part of the main loop that the box and the simulator share.
#include <unity.h>

#include <string>

#include "../support/fake_board.h"
#include "../support/fake_eeprom.h"
#include "upbox/control.h"

using namespace upbox;

void setUp() {}
void tearDown() {}

struct FakeHost : HostPort {
  std::string bytes;
  bool begun = false;
  std::size_t space = 1024;
  bool session_begun() override {
    const bool b = begun;
    begun = false;
    return b;
  }
  std::size_t room() override { return space; }
  int read() override {
    if (bytes.empty()) return -1;
    const int b = static_cast<unsigned char>(bytes[0]);
    bytes.erase(0, 1);
    return b;
  }
};

struct Rig {
  FakeEeprom& eeprom;
  FakeBoard board;
  FakeHost host;
  Control control{eeprom, host, board};
  std::uint32_t now = 0;

  explicit Rig(FakeEeprom& e, bool safe = false) : eeprom(e) {
    board.safe = safe;
    control.start();
  }
  std::string ask(const std::string& s) {
    board.sent.clear();
    host.bytes += s;
    do {
      control.poll(now++, true);
    } while (!control.bus_idle() || !host.bytes.empty());
    return board.sent;
  }
};

void test_settings_survive_a_restart() {
  FakeEeprom e;
  {
    Rig r(e);
    TEST_ASSERT_EQUAL_STRING("OK#OK#", (r.ask(":32#"), r.ask(":52,box.name,Shed#:23#")).c_str());
  }
  Rig r(e);
  r.ask(":32#");
  TEST_ASSERT_EQUAL_STRING("Shed#", r.ask(":51,box.name#").c_str());
}

void test_safe_mode_does_not_read_the_eeprom() {
  FakeEeprom e;
  {
    Rig r(e);
    r.ask(":32#:52,box.name,Shed#:23#");
  }
  Rig r(e, true);
  r.ask(":32#");
  TEST_ASSERT_EQUAL_STRING("#", r.ask(":51,box.name#").c_str());
}

void test_commands_wait_for_the_bus_and_for_room() {
  FakeEeprom e;
  Rig r(e);
  r.host.bytes = ":25#";
  r.control.poll(0, false);
  r.host.space = sizeof(Reply) - 1;
  r.control.poll(1, true);
  TEST_ASSERT_EQUAL_STRING("", r.board.sent.c_str());
  r.host.space = sizeof(Reply);
  r.control.poll(2, true);
  TEST_ASSERT_EQUAL_STRING("OK#", r.board.sent.c_str());
}

void test_a_new_host_is_seen_while_the_bus_is_taken() {
  FakeEeprom e;
  Rig r(e);
  r.ask(":32#");
  r.host.begun = true;
  r.control.poll(100, false);
  TEST_ASSERT_FALSE(r.host.begun);
  TEST_ASSERT_EQUAL_STRING("ERR,16#", r.ask(":33#").c_str());
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_settings_survive_a_restart);
  RUN_TEST(test_safe_mode_does_not_read_the_eeprom);
  RUN_TEST(test_commands_wait_for_the_bus_and_for_room);
  RUN_TEST(test_a_new_host_is_seen_while_the_bus_is_taken);
  return UNITY_END();
}

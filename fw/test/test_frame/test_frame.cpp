// SPDX-License-Identifier: GPL-3.0-or-later
#include <unity.h>

#include <string>

#include "upbox/frame.h"

using upbox::protocol::FrameParser;
using upbox::protocol::parse_int;
using Event = FrameParser::Event;

void setUp() {}
void tearDown() {}

// The last event other than kNone.
static Event feed(FrameParser& p, const std::string& s) {
  Event last = Event::kNone;
  for (char c : s) {
    Event e = p.feed(static_cast<std::uint8_t>(c));
    if (e != Event::kNone) last = e;
  }
  return last;
}

void test_plain_command() {
  FrameParser p;
  TEST_ASSERT_TRUE(feed(p, ":25#") == Event::kCommand);
  TEST_ASSERT_EQUAL_INT(25, p.number());
  TEST_ASSERT_EQUAL_STRING("", p.params());
}

void test_parameter_separators_are_the_same() {
  for (const char* s : {":51box.name#", ":51 box.name#", ":51,box.name#"}) {
    FrameParser p;
    TEST_ASSERT_TRUE(feed(p, s) == Event::kCommand);
    TEST_ASSERT_EQUAL_INT(51, p.number());
    TEST_ASSERT_EQUAL_STRING("box.name", p.params());
  }
}

void test_host_connects_in_mid_command() {
  FrameParser p;
  TEST_ASSERT_TRUE(feed(p, "name,Shed#\r\n:25#") == Event::kCommand);
  TEST_ASSERT_EQUAL_INT(25, p.number());
}

void test_colon_restarts() {
  FrameParser p;
  TEST_ASSERT_TRUE(feed(p, ":52,box.name,A:32#") == Event::kCommand);
  TEST_ASSERT_EQUAL_INT(32, p.number());
}

void test_reset_drops_a_started_command() {
  FrameParser p;
  feed(p, ":2");
  p.reset();
  TEST_ASSERT_TRUE(feed(p, "2#") == Event::kNone);
}

void test_length_limit() {
  FrameParser p;
  TEST_ASSERT_TRUE(feed(p, ":51" + std::string(60, 'x') + "#") == Event::kCommand);
  TEST_ASSERT_EQUAL_STRING(std::string(60, 'x').c_str(), p.params());
  TEST_ASSERT_TRUE(feed(p, ":51" + std::string(61, 'x') + "#") == Event::kBad);
  TEST_ASSERT_TRUE(feed(p, ":25#") == Event::kCommand);
}

void test_bad_format() {
  FrameParser p;
  for (const char* s : {":#", ":2#", ":ab#", ":-1#", ":2\r5#", ":25\x80#"}) {
    TEST_ASSERT_TRUE_MESSAGE(feed(p, s) == Event::kBad, s);
  }
}

void test_parse_int() {
  std::int32_t v = 0;
  TEST_ASSERT_TRUE(parse_int("-2147483648", v));
  TEST_ASSERT_EQUAL_INT32(INT32_MIN, v);
  TEST_ASSERT_TRUE(parse_int("+2147483647", v));
  TEST_ASSERT_EQUAL_INT32(INT32_MAX, v);
  for (const char* s : {"", "-", "1x", " 1", "1.5", "2147483648", "99999999999999999999999"}) {
    TEST_ASSERT_FALSE_MESSAGE(parse_int(s, v), s);
  }
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_plain_command);
  RUN_TEST(test_parameter_separators_are_the_same);
  RUN_TEST(test_host_connects_in_mid_command);
  RUN_TEST(test_colon_restarts);
  RUN_TEST(test_reset_drops_a_started_command);
  RUN_TEST(test_length_limit);
  RUN_TEST(test_bad_format);
  RUN_TEST(test_parse_int);
  return UNITY_END();
}

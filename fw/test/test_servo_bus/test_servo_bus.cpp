// SPDX-License-Identifier: GPL-3.0-or-later
// The packets of the servo and the limit of three without an answer (FP-14, FW-43).
#include <unity.h>

#include "../support/fake_servo.h"

using namespace upbox;
using Result = ServoBus::Result;

void setUp() {}
void tearDown() {}

struct Rig {
  FakeServo servo;
  ServoBus bus{servo};
  std::uint32_t now = 0xFFFFFF00;  // the clock wraps in every test

  // The result of the packet that is out.
  Result wait() {
    for (int i = 0; i < 20; ++i, ++now) {
      const Result r = bus.poll(now);
      if (r != Result::kNone) return r;
    }
    return Result::kNone;
  }
  Result ping() {
    while (!bus.ready(now) && !bus.stopped()) ++now;
    return bus.ping(now, 1) ? wait() : Result::kNone;
  }
  // Packets that go out within `ms`, asked for in every millisecond.
  std::size_t packets_in(std::uint32_t ms, bool retry = false) {
    const std::size_t before = servo.sent.size();
    for (; ms > 0; --ms, ++now) {
      if (retry) bus.retry();
      bus.poll(now);
      bus.ping(now, 1);
    }
    return servo.sent.size() - before;
  }
};

#define EXPECT_BYTES(expected, actual)                                                   \
  do {                                                                                   \
    const Bytes e = expected, a = actual;                                                \
    TEST_ASSERT_EQUAL_size_t(e.size(), a.size());                                        \
    TEST_ASSERT_EQUAL_HEX8_ARRAY(e.data(), a.data(), e.size());                          \
  } while (false)

// The examples of the manual, p. 4 to 6.
void test_packets_of_the_manual() {
  Rig r;
  r.servo.memory[0x38] = 0x18, r.servo.memory[0x39] = 0x05;
  TEST_ASSERT_TRUE(r.bus.ping(r.now, 1));
  EXPECT_BYTES((Bytes{0xFF, 0xFF, 1, 2, 1, 0xFB}), r.servo.sent.back());
  EXPECT_BYTES((Bytes{0xFF, 0xFF, 1, 2, 0, 0xFC}), Bytes(r.servo.line.begin(), r.servo.line.end()));
  TEST_ASSERT_TRUE(r.wait() == Result::kAnswered);
  r.now += 10;
  TEST_ASSERT_TRUE(r.bus.read(r.now, 1, 0x38, 2));
  EXPECT_BYTES((Bytes{0xFF, 0xFF, 1, 4, 2, 0x38, 2, 0xBE}), r.servo.sent.back());
  EXPECT_BYTES((Bytes{0xFF, 0xFF, 1, 4, 0, 0x18, 5, 0xDD}), Bytes(r.servo.line.begin(), r.servo.line.end()));
  TEST_ASSERT_TRUE(r.wait() == Result::kAnswered);
  TEST_ASSERT_EQUAL_HEX8(0x18, r.bus.data()[0]);
  TEST_ASSERT_EQUAL_HEX8(0x05, r.bus.data()[1]);
  r.now += 10;
  const std::uint8_t move[] = {0, 8, 0, 0, 0xE8, 3};
  TEST_ASSERT_TRUE(r.bus.write(r.now, 1, 0x2A, move, 6));
  EXPECT_BYTES((Bytes{0xFF, 0xFF, 1, 9, 3, 0x2A, 0, 8, 0, 0, 0xE8, 3, 0xD5}), r.servo.sent.back());
  TEST_ASSERT_TRUE(r.wait() == Result::kAnswered);
  TEST_ASSERT_EQUAL_HEX8(0xE8, r.servo.memory[0x2E]);
}

void test_the_longest_packets() {
  Rig r;
  std::uint8_t data[17];
  for (int i = 0; i < 17; ++i) data[i] = static_cast<std::uint8_t>(0xF0 + i);
  r.servo.id = 253;
  TEST_ASSERT_FALSE(r.bus.write(r.now, 253, 40, data, 17));
  TEST_ASSERT_FALSE(r.bus.read(r.now, 253, 40, 17));
  TEST_ASSERT_EQUAL_size_t(0, r.servo.sent.size());
  TEST_ASSERT_TRUE(r.bus.write(r.now, 253, 40, data, 16));
  TEST_ASSERT_TRUE(r.wait() == Result::kAnswered);
  r.now += 10;
  TEST_ASSERT_TRUE(r.bus.read(r.now, 253, 40, 16));
  TEST_ASSERT_TRUE(r.wait() == Result::kAnswered);
  TEST_ASSERT_EQUAL_HEX8_ARRAY(data, r.bus.data(), 16);
}

void test_the_status_of_an_answer() {
  Rig r;
  for (const int status : {0, 1, 0x2D, 0xFF}) {
    r.servo.status = static_cast<std::uint8_t>(status);
    TEST_ASSERT_TRUE(r.ping() == Result::kAnswered);
    TEST_ASSERT_EQUAL_HEX8(status, r.bus.status());
  }
}

void test_noise_before_an_answer() {
  for (const Bytes& noise : {Bytes{0}, Bytes{0xFF}, Bytes{0xFF, 0xFF}, Bytes{0xFF, 0xFF, 1}, Bytes{0xFF, 0xFF, 1, 2},
                             Bytes{0xFF, 0xFF, 1, 2, 0, 0}, Bytes{0xFF, 0xFF, 2, 2, 0, 0xFB}, Bytes(40, 0xFF), Bytes(60, 0x55)}) {
    Rig r;
    r.servo.before = noise;
    TEST_ASSERT_TRUE(r.ping() == Result::kAnswered);
    TEST_ASSERT_EQUAL_HEX8(0, r.bus.status());
  }
}

void test_noise_without_end_does_not_keep_the_loop() {
  Rig r;
  r.servo.before = Bytes(10000, 0xFF);
  r.servo.lose = 1;
  TEST_ASSERT_TRUE(r.bus.ping(r.now, 1));
  r.bus.poll(r.now);
  TEST_ASSERT_EQUAL_size_t(10000 - 64, r.servo.line.size());
  TEST_ASSERT_TRUE(r.wait() == Result::kUnanswered);
}

void test_a_broken_answer_is_none() {
  for (int byte = 0; byte < 8; ++byte) {
    Rig r;
    r.servo.spoil = byte;
    r.bus.read(r.now, 1, 0x38, 2);
    TEST_ASSERT_TRUE(r.wait() == Result::kUnanswered);
  }
  for (std::size_t size = 0; size < 6; ++size) {
    Rig r;
    r.servo.keep = size;
    TEST_ASSERT_TRUE(r.ping() == Result::kUnanswered);
  }
}

void test_the_answer_of_another_question() {
  Rig r;
  r.servo.before = {0xFF, 0xFF, 1, 2, 0, 0xFC};  // of a ping
  r.servo.keep = 0;
  r.bus.read(r.now, 1, 0x38, 2);
  TEST_ASSERT_TRUE(r.wait() == Result::kUnanswered);
  r.servo.before = {0xFF, 0xFF, 7, 2, 0, 0xF6};  // of another servo
  TEST_ASSERT_TRUE(r.ping() == Result::kUnanswered);
}

void test_the_time_limit() {
  Rig r;
  r.servo.there = false;
  r.bus.ping(r.now, 1);
  TEST_ASSERT_TRUE(r.bus.poll(r.now + 3) == Result::kNone);
  TEST_ASSERT_TRUE(r.bus.poll(r.now + 4) == Result::kUnanswered);
  TEST_ASSERT_TRUE(r.bus.poll(r.now + 5) == Result::kNone);  // once
  // The main loop was away for long, but the answer came in time.
  Rig s;
  s.bus.ping(s.now, 1);
  TEST_ASSERT_TRUE(s.bus.poll(s.now + 500) == Result::kAnswered);
}

void test_a_late_answer_does_not_count_for_the_next_packet() {
  Rig r;
  r.servo.there = false;
  TEST_ASSERT_TRUE(r.ping() == Result::kUnanswered);
  r.servo.line = {0xFF, 0xFF, 1, 2, 0, 0xFC};
  TEST_ASSERT_TRUE(r.ping() == Result::kUnanswered);  // send() drops it
  TEST_ASSERT_EQUAL_size_t(2, r.servo.sent.size());
}

void test_only_one_packet_at_a_time() {
  Rig r;
  TEST_ASSERT_TRUE(r.bus.ping(r.now, 1));
  TEST_ASSERT_FALSE(r.bus.ping(r.now + 1, 1));
  TEST_ASSERT_FALSE(r.bus.read(r.now + 1, 1, 0x38, 2));
  TEST_ASSERT_TRUE(r.bus.poll(r.now + 1) == Result::kAnswered);
  TEST_ASSERT_FALSE(r.bus.ping(r.now + 4, 1));
  TEST_ASSERT_TRUE(r.bus.ping(r.now + 5, 1));
}

void test_three_unanswered_packets_stop_the_bus() {
  Rig r;
  r.servo.there = false;
  TEST_ASSERT_EQUAL_size_t(3, r.packets_in(60000));
  TEST_ASSERT_TRUE(r.bus.stopped());
  const std::uint8_t data = 0;
  TEST_ASSERT_FALSE(r.bus.read(r.now, 1, 0x38, 2));
  TEST_ASSERT_FALSE(r.bus.write(r.now, 1, 40, &data, 1));
  r.servo.there = true;  // nothing but the user starts it again
  TEST_ASSERT_EQUAL_size_t(0, r.packets_in(60000));
  r.bus.retry();
  TEST_ASSERT_TRUE(r.ping() == Result::kAnswered);
}

void test_broken_answers_stop_the_bus_too() {
  Rig r;
  r.servo.spoil = 5;
  TEST_ASSERT_EQUAL_size_t(3, r.packets_in(60000));
}

void test_an_answer_starts_the_count_again() {
  Rig r;
  for (int i = 0; i < 5; ++i) {
    r.servo.lose = 2;
    TEST_ASSERT_TRUE(r.ping() == Result::kUnanswered);
    TEST_ASSERT_TRUE(r.ping() == Result::kUnanswered);
    TEST_ASSERT_TRUE(r.ping() == Result::kAnswered);
  }
}

// Called after every stop, retry() gives three packets per 1.2 s.
void test_a_loop_of_retries_has_a_limit() {
  Rig r;
  r.servo.there = false;
  std::size_t packets = 0;
  for (int i = 0; i < 12000; ++i) {
    if (r.bus.stopped()) r.bus.retry();
    packets += r.packets_in(1);
  }
  TEST_ASSERT_UINT_WITHIN(2, 30, packets);
  TEST_ASSERT_LESS_OR_EQUAL(1, r.packets_in(1000, true));  // and without a stop none at all
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_packets_of_the_manual);
  RUN_TEST(test_the_longest_packets);
  RUN_TEST(test_the_status_of_an_answer);
  RUN_TEST(test_noise_before_an_answer);
  RUN_TEST(test_noise_without_end_does_not_keep_the_loop);
  RUN_TEST(test_a_broken_answer_is_none);
  RUN_TEST(test_the_answer_of_another_question);
  RUN_TEST(test_the_time_limit);
  RUN_TEST(test_a_late_answer_does_not_count_for_the_next_packet);
  RUN_TEST(test_only_one_packet_at_a_time);
  RUN_TEST(test_three_unanswered_packets_stop_the_bus);
  RUN_TEST(test_broken_answers_stop_the_bus_too);
  RUN_TEST(test_an_answer_starts_the_count_again);
  RUN_TEST(test_a_loop_of_retries_has_a_limit);
  return UNITY_END();
}

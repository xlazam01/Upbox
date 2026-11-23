// SPDX-License-Identifier: GPL-3.0-or-later

#include <unity.h>

#include "upbox_pins.h"

void setUp() {}
void tearDown() {}

// The generated header compiles and keeps the pins firmware relies on (ADR 0009).
void test_generated_pins_are_usable() {
  using upbox::pins::Port;
  TEST_ASSERT_TRUE(upbox::pins::kStep1.port == Port::A);  // floorplan R3 pin map (#119)
  TEST_ASSERT_EQUAL_UINT8(6, upbox::pins::kStep1.number);
  TEST_ASSERT_EQUAL_UINT8(10, upbox::pins::kIsPo6BaseAdcChannel);
  TEST_ASSERT_EQUAL_HEX8(0x20, upbox::pins::expander_base::kAddress);
  TEST_ASSERT_EQUAL_HEX8(0x10, upbox::pins::expander_ext::kAddress);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_generated_pins_are_usable);
  return UNITY_END();
}

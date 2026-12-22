// SPDX-License-Identifier: GPL-3.0-or-later
#include <unity.h>

#include <cstring>
#include <set>

#include "upbox/settings.h"

using namespace upbox;

void setUp() {}
void tearDown() {}

void test_table_is_sorted_and_numbers_are_unique() {
  std::set<int> numbers;
  for (std::size_t i = 0; i < kSettingCount; ++i) {
    const SettingDef& d = setting_def(static_cast<Key>(i));
    if (i > 0) {
      TEST_ASSERT_TRUE_MESSAGE(std::strcmp(setting_def(static_cast<Key>(i - 1)).key, d.key) < 0, d.key);
    }
    TEST_ASSERT_TRUE_MESSAGE(numbers.insert(d.number).second, d.key);
    TEST_ASSERT_LESS_THAN_size_t(24, std::strlen(d.key));
    if (d.type == Type::kText) TEST_ASSERT_LESS_OR_EQUAL_INT32(static_cast<int>(kMaxText), d.max);
  }
}

void test_defaults_are_valid_and_free_of_conflicts() {
  Settings s;
  for (std::size_t i = 0; i < kSettingCount; ++i) {
    const Key k = static_cast<Key>(i);
    const SettingDef& d = setting_def(k);
    if (d.type != Type::kText) {
      TEST_ASSERT_TRUE_MESSAGE(s.set_value(k, d.def), d.key);
    }
    TEST_ASSERT_TRUE_MESSAGE(s.conflict_with(k) == Key::kCount, d.key);
  }
}

void test_range() {
  Settings s;
  TEST_ASSERT_TRUE(s.set_value(Key::po_2_trip_ma, 3000));
  TEST_ASSERT_FALSE(s.set_value(Key::po_2_trip_ma, 3001));
  TEST_ASSERT_EQUAL_INT32(3000, s.value(Key::po_2_trip_ma));
  TEST_ASSERT_TRUE(s.set_value(Key::mot_1_usteps, 64));
  TEST_ASSERT_FALSE(s.set_value(Key::mot_1_usteps, 48));
}

void test_current_caps_cannot_be_exceeded() {  // FW-31, #33
  TEST_ASSERT_EQUAL_INT32(1100, setting_def(Key::mot_1_run_ma).max);
  TEST_ASSERT_EQUAL_INT32(330, setting_def(Key::mot_1_hold_ma).max);
  TEST_ASSERT_EQUAL_INT32(5000, setting_def(Key::po_1_trip_ma).max);
  TEST_ASSERT_EQUAL_INT32(11500, setting_def(Key::in_trip_ma).max);
}

void test_text() {
  Settings s;
  TEST_ASSERT_TRUE(s.set_text(Key::box_name, "Shed 1"));
  TEST_ASSERT_FALSE(s.set_text(Key::box_name, "sixteen letters!"));
  for (const char* bad : {"a,b", "a:b", "a#b", "a|b", "a\nb"}) TEST_ASSERT_FALSE(s.set_text(Key::box_name, bad));
  TEST_ASSERT_EQUAL_STRING("Shed 1", s.text(Key::box_name));
  TEST_ASSERT_EQUAL_STRING("", s.text(Key::po_1_name));
  TEST_ASSERT_FALSE(s.set_value(Key::box_name, 1));
  TEST_ASSERT_FALSE(s.set_text(Key::led_on, "1"));
}

void test_reset_keeps_the_other_scope() {
  Settings s;
  s.set_text(Key::box_name, "Shed");
  s.set_text(Key::po_2_name, "Camera");
  s.set_value(Key::mot_1_run_ma, 500);
  s.reset(Scope::kProfile);
  TEST_ASSERT_EQUAL_STRING("Shed", s.text(Key::box_name));
  TEST_ASSERT_EQUAL_STRING("", s.text(Key::po_2_name));
  TEST_ASSERT_EQUAL_INT32(800, s.value(Key::mot_1_run_ma));
}

void test_conflicts_name_the_other_setting() {
  Settings s;
  s.set_value(Key::mot_1_run_ma, 100);
  TEST_ASSERT_TRUE(s.conflict_with(Key::mot_1_run_ma) == Key::mot_1_hold_ma);
  TEST_ASSERT_TRUE(s.conflict_with(Key::mot_1_hold_ma) == Key::mot_1_run_ma);
  s.set_value(Key::fan_start, 480);
  TEST_ASSERT_TRUE(s.conflict_with(Key::fan_start) == Key::fan_full);
  s.set_value(Key::mot_3_fitted, 1);
  TEST_ASSERT_TRUE(s.conflict_with(Key::mot_3_fitted) == Key::kCount);
  s.set_value(Key::mot_2_role, 1);
  TEST_ASSERT_TRUE(s.conflict_with(Key::mot_2_role) == Key::mot_3_fitted);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_table_is_sorted_and_numbers_are_unique);
  RUN_TEST(test_defaults_are_valid_and_free_of_conflicts);
  RUN_TEST(test_range);
  RUN_TEST(test_current_caps_cannot_be_exceeded);
  RUN_TEST(test_text);
  RUN_TEST(test_reset_keeps_the_other_scope);
  RUN_TEST(test_conflicts_name_the_other_setting);
  return UNITY_END();
}

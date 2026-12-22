// SPDX-License-Identifier: GPL-3.0-or-later
#include <unity.h>

#include "../support/fake_eeprom.h"

using namespace upbox;
using Result = SettingsStore::Result;

void setUp() {}
void tearDown() {}

static std::uint32_t now = 0;

static Result save(SettingsStore& store, const Settings& s) {
  store.start_save(s);
  for (int i = 0; i < 100000; ++i) {
    const Result r = store.poll(now++);
    if (r != Result::kBusy) return r;
  }
  TEST_FAIL_MESSAGE("save never ends");
  return Result::kFailed;
}

// What a box with this EEPROM knows after a power cycle.
struct Boot {
  Settings settings;
  SettingsStore store;
  explicit Boot(FakeEeprom& e) : store(e) { store.load(settings); }
};

static void save_name(FakeEeprom& e, const char* name) {
  Boot b(e);
  b.settings.set_text(Key::box_name, name);
  b.settings.set_text(Key::po_2_name, name);
  TEST_ASSERT_TRUE(save(b.store, b.settings) == Result::kSaved);
}

void test_crc_is_zlibs() {
  TEST_ASSERT_EQUAL_HEX32(0xCBF43926, crc32(reinterpret_cast<const std::uint8_t*>("123456789"), 9));
}

void test_blank_eeprom_is_a_new_box() {
  FakeEeprom e;
  Boot b(e);
  TEST_ASSERT_FALSE(b.store.fault());
  TEST_ASSERT_EQUAL_STRING("", b.settings.text(Key::box_name));
}

void test_values_survive_a_power_cycle() {
  FakeEeprom e;
  {
    Boot b(e);
    b.settings.set_text(Key::box_name, "Shed 1");
    b.settings.set_value(Key::mot_1_run_ma, 650);
    b.settings.set_value(Key::cal_in_temp, -123);
    TEST_ASSERT_TRUE(save(b.store, b.settings) == Result::kSaved);
  }
  Boot b(e);
  TEST_ASSERT_EQUAL_STRING("Shed 1", b.settings.text(Key::box_name));
  TEST_ASSERT_EQUAL_INT32(650, b.settings.value(Key::mot_1_run_ma));
  TEST_ASSERT_EQUAL_INT32(-123, b.settings.value(Key::cal_in_temp));
}

void test_newest_copy_wins_over_many_saves() {
  FakeEeprom e;
  for (const char* n : {"one", "two", "three", "four", "five"}) {
    save_name(e, n);
    TEST_ASSERT_EQUAL_STRING(n, Boot(e).settings.text(Key::box_name));
  }
}

void test_one_damaged_copy_falls_back_to_the_other() {
  FakeEeprom e;
  save_name(e, "old");
  save_name(e, "new");
  for (int scope = 0; scope < 2; ++scope) e.memory[SettingsStore::kAddress[scope][1] + 20] ^= 1;
  Boot b(e);
  TEST_ASSERT_FALSE(b.store.fault());
  TEST_ASSERT_EQUAL_STRING("old", b.settings.text(Key::box_name));
  TEST_ASSERT_EQUAL_STRING("old", b.settings.text(Key::po_2_name));
  save_name(e, "newer");  // must replace the damaged copy, not the good one
  TEST_ASSERT_EQUAL_STRING("newer", Boot(e).settings.text(Key::box_name));
}

void test_both_damaged_runs_on_defaults_and_reports_it() {
  FakeEeprom e;
  save_name(e, "a");
  save_name(e, "b");
  for (std::size_t i = 0; i < e.memory.size(); ++i) e.memory[i] = static_cast<std::uint8_t>(i * 7);
  Boot b(e);
  TEST_ASSERT_TRUE(b.store.fault());
  TEST_ASSERT_EQUAL_STRING("", b.settings.text(Key::box_name));
  TEST_ASSERT_TRUE(save(b.store, b.settings) == Result::kSaved);
  TEST_ASSERT_FALSE(b.store.fault());
}

void test_power_loss_at_any_page_keeps_one_whole_set_per_scope() {
  FakeEeprom full;
  save_name(full, "old");
  const int before = full.writes;
  FakeEeprom done = full;
  save_name(done, "new");
  const int pages = done.writes - before;
  TEST_ASSERT_GREATER_THAN_INT(3, pages);
  for (int cut = 0; cut <= pages; ++cut) {
    FakeEeprom e = full;
    e.cut_after_writes = before + cut;
    {
      Boot b(e);
      b.settings.set_text(Key::box_name, "new");
      b.settings.set_text(Key::po_2_name, "new");
      save(b.store, b.settings);
    }
    Boot b(e);
    TEST_ASSERT_FALSE(b.store.fault());
    for (Key k : {Key::box_name, Key::po_2_name}) {
      const char* t = b.settings.text(k);
      TEST_ASSERT_TRUE(std::strcmp(t, "old") == 0 || std::strcmp(t, "new") == 0);
    }
    if (cut == pages) TEST_ASSERT_EQUAL_STRING("new", b.settings.text(Key::box_name));
  }
}

void test_a_silent_or_protected_eeprom_fails_and_reports() {
  FakeEeprom e;
  e.silent = true;
  Boot b(e);
  TEST_ASSERT_TRUE(b.store.fault());
  TEST_ASSERT_TRUE(save(b.store, b.settings) == Result::kFailed);

  FakeEeprom p;
  Boot c(p);
  p.protect = true;
  TEST_ASSERT_TRUE(save(c.store, c.settings) == Result::kFailed);
  TEST_ASSERT_TRUE(c.store.fault());
}

void test_a_refused_page_is_tried_again() {
  FakeEeprom e;
  Boot b(e);
  e.fail_writes = 2;
  TEST_ASSERT_TRUE(save(b.store, b.settings) == Result::kSaved);
}

void test_the_largest_set_fits() {
  FakeEeprom e;
  Boot b(e);
  for (std::size_t i = 0; i < kSettingCount; ++i) {
    b.settings.set_text(static_cast<Key>(i), "fifteen letters");
  }
  TEST_ASSERT_TRUE(save(b.store, b.settings) == Result::kSaved);
  TEST_ASSERT_EQUAL_STRING("fifteen letters", Boot(e).settings.text(Key::po_4_name));
}

// A record of other firmware: an unknown number is skipped, a missing or impossible value is the default (FW-57).
void test_record_of_other_firmware() {
  std::vector<std::uint8_t> r = {0x55, 0x50, 0x58, 0x53, 1, 1, 0, 0, 1, 0, 0, 0, 0, 0, 0, 0};
  auto entry = [&](std::uint16_t number, std::vector<std::uint8_t> v) {
    r.push_back(static_cast<std::uint8_t>(number));
    r.push_back(static_cast<std::uint8_t>(number >> 8));
    r.push_back(static_cast<std::uint8_t>(v.size()));
    r.insert(r.end(), v.begin(), v.end());
  };
  entry(9999, {1, 2, 3});
  entry(setting_def(Key::box_name).number, {'S', 'h', 'e', 'd'});
  entry(setting_def(Key::fan_min).number, {200, 0, 0, 0});  // above its range
  r[6] = static_cast<std::uint8_t>(r.size() - 16);
  const std::uint32_t crc = crc32(r.data() + 16, r.size() - 16, crc32(r.data(), 12));
  for (int i = 0; i < 4; ++i) r[12 + i] = static_cast<std::uint8_t>(crc >> (8 * i));
  FakeEeprom e;
  std::copy(r.begin(), r.end(), e.memory.begin() + SettingsStore::kAddress[1][0]);
  Boot b(e);
  TEST_ASSERT_FALSE(b.store.fault());
  TEST_ASSERT_EQUAL_STRING("Shed", b.settings.text(Key::box_name));
  TEST_ASSERT_EQUAL_INT32(20, b.settings.value(Key::fan_min));
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_crc_is_zlibs);
  RUN_TEST(test_blank_eeprom_is_a_new_box);
  RUN_TEST(test_values_survive_a_power_cycle);
  RUN_TEST(test_newest_copy_wins_over_many_saves);
  RUN_TEST(test_one_damaged_copy_falls_back_to_the_other);
  RUN_TEST(test_both_damaged_runs_on_defaults_and_reports_it);
  RUN_TEST(test_power_loss_at_any_page_keeps_one_whole_set_per_scope);
  RUN_TEST(test_a_silent_or_protected_eeprom_fails_and_reports);
  RUN_TEST(test_a_refused_page_is_tried_again);
  RUN_TEST(test_the_largest_set_fits);
  RUN_TEST(test_record_of_other_firmware);
  return UNITY_END();
}

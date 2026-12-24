// SPDX-License-Identifier: GPL-3.0-or-later
// The pause of the current scan (#342): no value may ever get into the place of another output.
#include <unity.h>

#include <cstdlib>

#include "upbox/adc_pause.h"

using namespace upbox;

void setUp() {}
void tearDown() {}

constexpr std::size_t kChannels = 4, kValues = 4 * 478;

// An ADC with its DMA. Every value in the ring is the slot that was converted.
struct FakeAdc : AdcPausePort {
  enum Fault { kNoFault, kStopLate, kLostInScan, kLostInRest, kDoubled, kSlowInRing, kNoStop, kNoEnd, kNoResume };
  Fault fault = kNoFault;
  std::uint8_t ring[kValues];
  std::size_t at = 0;
  std::size_t channel = 0;  // of the scan
  bool overrun = false;
  int slow = 0;
  bool scanning = true;

  FakeAdc() {
    for (std::size_t i = 0; i < kValues; ++i) ring[i] = i % kChannels;
  }
  void write(std::size_t value) {
    ring[at] = static_cast<std::uint8_t>(value);
    at = (at + 1) % kValues;
  }
  void run(int conversions) {
    TEST_ASSERT_TRUE(scanning);
    for (int i = 0; i < conversions; ++i) {
      if (fault == kLostInScan && i == 1) {
        overrun = true;
      } else {
        write(channel);
      }
      channel = (channel + 1) % kChannels;
    }
  }
  bool right() const {
    for (std::size_t i = 0; i < kValues; ++i) {
      if (ring[i] != i % kChannels) return false;
    }
    return true;
  }

  bool stop() override {
    scanning = false;
    return fault != kNoStop;
  }
  bool convert_fast(std::size_t slot) override {
    if (fault != kLostInRest) write(slot);
    if (fault == kDoubled) write(slot);
    return true;
  }
  bool convert_slow(std::uint16_t& code) override {
    if (slow == 1 && fault == kSlowInRing) write(9);
    if (slow == 1 && fault == kStopLate) write(channel);  // DMA was slow with the last value before the stop
    code = static_cast<std::uint16_t>(1000 + slow++);
    return fault != kNoEnd;
  }
  bool resume() override {
    if (fault == kNoResume) return false;
    channel = 0;
    scanning = true;
    return true;
  }
  std::size_t position() const override { return at; }
  bool lost() const override { return overrun; }
};

void test_many_pauses_keep_every_value_in_its_place() {
  FakeAdc adc;
  std::uint16_t codes[kSlowReadings];
  std::srand(1);
  for (int i = 0; i < 100000; ++i) {
    adc.run(std::rand() % 40);  // also none at all, and stops in every place of a scan and of the ring
    adc.slow = 0;
    TEST_ASSERT_TRUE(pause_adc(adc, kChannels, kValues, kSlowReadings, codes));
    TEST_ASSERT_EQUAL_UINT(0, adc.at % kChannels);
    TEST_ASSERT_EQUAL_UINT16(1000, codes[0]);
    TEST_ASSERT_EQUAL_UINT16(1002, codes[2]);
    if (i % 100 == 0) TEST_ASSERT_TRUE(adc.right());
  }
  adc.run(kValues);
  TEST_ASSERT_TRUE(adc.right());
}

// Whatever goes wrong: either the pause says so, or every value is in its place.
void test_a_slip_never_goes_unnoticed() {
  for (int fault = FakeAdc::kStopLate; fault <= FakeAdc::kNoResume; ++fault) {
    int noticed = 0;
    for (int before = 2; before < 2 + static_cast<int>(kValues); ++before) {
      FakeAdc adc;
      adc.fault = static_cast<FakeAdc::Fault>(fault);
      adc.run(before);
      std::uint16_t codes[kSlowReadings];
      if (!pause_adc(adc, kChannels, kValues, kSlowReadings, codes)) {
        ++noticed;
        continue;
      }
      TEST_ASSERT_TRUE_MESSAGE(adc.right(), "a value in the wrong place");
      adc.fault = FakeAdc::kNoFault;
      adc.run(kValues);
      TEST_ASSERT_TRUE_MESSAGE(adc.right(), "a value in the wrong place");
    }
    TEST_ASSERT_GREATER_THAN_INT(0, noticed);
  }
}

void test_one_reading_fills_the_others() {
  FakeAdc adc;
  std::uint16_t codes[kSlowReadings];
  TEST_ASSERT_TRUE(pause_adc(adc, kChannels, kValues, 1, codes));
  TEST_ASSERT_EQUAL_INT(1, adc.slow);
  for (const std::uint16_t code : codes) TEST_ASSERT_EQUAL_UINT16(1000, code);
}

void test_a_slow_channel_needs_two_pauses() {
  SlowChannel c;
  std::uint16_t mean = 0, lowest = 0, highest = 0;
  TEST_ASSERT_FALSE(c.sample(mean, lowest, highest));
  c.add({10, 20, 30});
  TEST_ASSERT_FALSE(c.sample(mean, lowest, highest));
  c.add({40, 50, 61});
  TEST_ASSERT_TRUE(c.sample(mean, lowest, highest));
  TEST_ASSERT_EQUAL_UINT16(35, mean);
  TEST_ASSERT_EQUAL_UINT16(10, lowest);
  TEST_ASSERT_EQUAL_UINT16(61, highest);
  c.add({16380, 16380, 16380});  // the oldest go
  c.add({16380, 16380, 16380});
  TEST_ASSERT_TRUE(c.sample(mean, lowest, highest));
  TEST_ASSERT_EQUAL_UINT16(16380, mean);
  TEST_ASSERT_EQUAL_UINT16(16380, lowest);

  c.clear();
  TEST_ASSERT_FALSE(c.sample(mean, lowest, highest));
  c.add({1, 2, 3});
  TEST_ASSERT_FALSE(c.sample(mean, lowest, highest));  // not with a reading from before
  c.add({1, 2, 3});
  TEST_ASSERT_TRUE(c.sample(mean, lowest, highest));
  TEST_ASSERT_EQUAL_UINT16(3, highest);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_many_pauses_keep_every_value_in_its_place);
  RUN_TEST(test_a_slip_never_goes_unnoticed);
  RUN_TEST(test_one_reading_fills_the_others);
  RUN_TEST(test_a_slow_channel_needs_two_pauses);
  return UNITY_END();
}

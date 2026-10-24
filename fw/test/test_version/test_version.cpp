// SPDX-License-Identifier: GPL-3.0-or-later

#include <unity.h>

#include <cstdio>

#include "upbox_version.h"

void setUp() {}
void tearDown() {}

void test_version_string_matches_components() {
  char expected[16];
  std::snprintf(expected, sizeof expected, "%u.%u.%u", upbox::kFirmwareVersionMajor,
                upbox::kFirmwareVersionMinor, upbox::kFirmwareVersionPatch);
  TEST_ASSERT_EQUAL_STRING(expected, upbox::kFirmwareVersion);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_version_string_matches_components);
  return UNITY_END();
}

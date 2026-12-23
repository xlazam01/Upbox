// SPDX-License-Identifier: GPL-3.0-or-later
// The shared test vector of the profile CRC: sw/protocol/testdata/README.md.
#pragma once

#include <unity.h>

#include <fstream>
#include <string>
#include <utility>
#include <vector>

struct ExampleProfile {
  std::vector<std::pair<std::string, std::string>> settings;  // key, value as in `:52`
  std::string crc;
};

// Reads the one-setting-per-line layout of the file, not JSON in general.
inline ExampleProfile example_profile() {
  const std::string here = __FILE__;  // relative to fw/, where `pio test` runs, or absolute
  const std::string dir = here.substr(0, here.find_last_of("/\\")) + "/../../../sw/protocol/testdata/";
  ExampleProfile p;
  std::ifstream crc(dir + "example.crc");
  crc >> p.crc;
  std::ifstream file(dir + "example.upbox.json");
  TEST_ASSERT_TRUE_MESSAGE(file.good() && p.crc.size() == 8, dir.c_str());
  bool inside = false;
  for (std::string line; std::getline(file, line);) {
    if (line.find("\"settings\": {") != std::string::npos) {
      inside = true;
    } else if (inside && line.find('}') != std::string::npos) {
      break;
    } else if (inside) {
      const std::size_t key = line.find('"') + 1, key_end = line.find('"', key);
      std::string value = line.substr(key_end + 3);
      while (value.back() == '\r' || value.back() == ',') value.pop_back();
      if (value[0] == '"') {
        std::string text;
        for (std::size_t i = 1; i + 1 < value.size(); ++i) {
          if (value[i] == '\\') ++i;
          text += value[i];
        }
        value = text;
      }
      p.settings.emplace_back(line.substr(key, key_end - key), value);
    }
  }
  return p;
}

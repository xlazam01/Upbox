// SPDX-License-Identifier: GPL-3.0-or-later
// The AT24C256C of the box as a file: a plain image of its 32 KB.
#pragma once

#include <algorithm>
#include <cstdio>
#include <string>
#include <vector>

#include "upbox/settings_store.h"

namespace sim {

class FileEeprom final : public upbox::EepromPort {
 public:
  static constexpr std::size_t kSize = 32768;
  static constexpr std::size_t kPage = 64;

  bool silent = false;  // it does not answer: every transfer fails

  ~FileEeprom() {
    if (file_ != nullptr) std::fclose(file_);
  }

  // Creates a blank EEPROM when there is no such file. False with a message in `error`. Without open() the
  // content is gone when the program ends.
  bool open(const std::string& path, std::string& error) {
    file_ = std::fopen(path.c_str(), "r+b");
    if (file_ == nullptr) {
      file_ = std::fopen(path.c_str(), "w+bx");  // x: never empties a file that is there but cannot be opened
      if (file_ == nullptr || std::fwrite(memory_.data(), 1, kSize, file_) != kSize || std::fflush(file_) != 0) {
        error = "cannot open or create " + path;
        return false;
      }
      return true;
    }
    if (std::fread(memory_.data(), 1, kSize, file_) != kSize || std::fgetc(file_) != EOF) {
      error = path + " is not an EEPROM image of " + std::to_string(kSize) + " bytes";
      return false;
    }
    return true;
  }

  void start_read(std::uint16_t address, std::uint8_t* data, std::uint16_t size) override {
    state_ = silent ? State::kFailed : State::kDone;
    if (silent) return;
    for (std::size_t i = 0; i < size; ++i) data[i] = memory_[(address + i) % kSize];
  }

  // Written to the file at once, so the program can be stopped at any time, like the box.
  void start_write(std::uint16_t address, const std::uint8_t* data, std::uint16_t size) override {
    state_ = State::kFailed;
    if (silent) return;
    const std::size_t page = address % kSize / kPage * kPage;
    for (std::size_t i = 0; i < size; ++i) {
      memory_[page + (address + i) % kPage] = data[i];  // the chip wraps inside the page
    }
    state_ = keep(page) ? State::kDone : State::kFailed;
  }

  // Copy 0 or 1 of all settings is damaged: a header of zeros is neither valid nor blank. The next start sees it.
  bool damage(int copy) {
    bool kept = true;
    for (const auto& scope : upbox::SettingsStore::kAddress) {
      std::fill_n(memory_.begin() + scope[copy], upbox::SettingsStore::kHeader, std::uint8_t{0});
      kept = keep(scope[copy]) && kept;
    }
    return kept;
  }

  State state() override { return state_; }

 private:
  bool keep(std::size_t page) {
    return file_ == nullptr || (std::fseek(file_, static_cast<long>(page), SEEK_SET) == 0 &&
                                std::fwrite(&memory_[page], 1, kPage, file_) == kPage && std::fflush(file_) == 0);
  }

  std::vector<std::uint8_t> memory_ = std::vector<std::uint8_t>(kSize, 0xFF);
  std::FILE* file_ = nullptr;
  State state_ = State::kDone;
};

}  // namespace sim

// SPDX-License-Identifier: GPL-3.0-or-later
// The AT24C256C of the box as a file: a plain image of its 32 KB.
#pragma once

#include <cstdio>
#include <string>
#include <vector>

#include "upbox/settings_store.h"

namespace sim {

class FileEeprom final : public upbox::EepromPort {
 public:
  static constexpr std::size_t kSize = 32768;
  static constexpr std::size_t kPage = 64;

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
    for (std::size_t i = 0; i < size; ++i) data[i] = memory_[(address + i) % kSize];
    state_ = State::kDone;
  }

  // Written to the file at once, so the program can be stopped at any time, like the box.
  void start_write(std::uint16_t address, const std::uint8_t* data, std::uint16_t size) override {
    const std::size_t page = address % kSize / kPage * kPage;
    for (std::size_t i = 0; i < size; ++i) {
      memory_[page + (address + i) % kPage] = data[i];  // the chip wraps inside the page
    }
    state_ = State::kDone;
    if (file_ != nullptr && (std::fseek(file_, static_cast<long>(page), SEEK_SET) != 0 ||
                             std::fwrite(&memory_[page], 1, kPage, file_) != kPage || std::fflush(file_) != 0)) {
      state_ = State::kFailed;
    }
  }

  State state() override { return state_; }

 private:
  std::vector<std::uint8_t> memory_ = std::vector<std::uint8_t>(kSize, 0xFF);
  std::FILE* file_ = nullptr;
  State state_ = State::kDone;
};

}  // namespace sim

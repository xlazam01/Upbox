// SPDX-License-Identifier: GPL-3.0-or-later
// The positions in the EEPROM: the ring alone, and the whole box through power cuts, restarts and faults (FW-34, FW-35,
// FW-54, IO-01, IO-02; #349).
#include <unity.h>

#include <algorithm>
#include <cstdio>
#include <cstdlib>
#include <functional>
#include <memory>
#include <string>
#include <tuple>
#include <vector>

#include "../support/move_rig.h"
#include "upbox/position_store.h"
#include "upbox/profile.h"

using Trouble = sim::Tmc2209::Trouble;
using Place = PositionStore::Place;
using State = PositionStore::State;

void setUp() {}
void tearDown() {}

struct Random {
  std::uint32_t seed;
  std::uint32_t operator()(std::uint32_t below) {
    seed = seed * 1664525U + 1013904223U;
    return (seed >> 8) % below;
  }
};

constexpr int kRing = PositionStore::kAddress, kPage = 64;

// ---- the ring alone

struct Keeper {
  FakeEeprom& eeprom;
  Settings settings;
  PositionStore store{eeprom, settings};
  std::uint32_t now = 0xFFFFFF00;  // the clock wraps

  explicit Keeper(FakeEeprom& e, const std::function<void(Settings&)>& change = nullptr) : eeprom(e) {
    if (change) change(settings);
    store.load();
    for (int c = 1; c <= 3; ++c) store.keep(c, store.read(c));
  }
  void settle() {
    for (int i = 0; !store.settled() || store.on_bus(); ++i, ++now) {
      TEST_ASSERT_TRUE(i < 1000);
      store.poll(now, true);
    }
  }
  void put(int channel, std::int32_t position, bool trusted = true, int mscnt = -1) {
    Place p;
    p.position = position;
    p.trusted = trusted;
    p.counted = mscnt >= 0;
    p.mscnt = static_cast<std::uint16_t>(mscnt < 0 ? 0 : mscnt);
    store.keep(channel, p);
  }
  void store_one(int channel, std::int32_t position, bool trusted = true, int mscnt = -1) {
    put(channel, position, trusted, mscnt);
    settle();
    TEST_ASSERT_EQUAL(static_cast<int>(State::kStored), static_cast<int>(store.state(channel)));
  }
};

void expect_place(const FakeEeprom& from, int channel, std::int32_t position, bool trusted, int mscnt = -1) {
  FakeEeprom e = from;
  e.before_write = nullptr;
  const Place p = Keeper(e).store.read(channel);
  TEST_ASSERT_EQUAL_INT32(position, p.position);
  TEST_ASSERT_EQUAL(trusted, p.trusted);
  TEST_ASSERT_EQUAL(mscnt >= 0, p.counted);
  TEST_ASSERT_EQUAL(mscnt < 0 ? 0 : mscnt, p.mscnt);
}

void test_a_new_eeprom() {
  FakeEeprom e;
  Keeper k(e);
  k.settle();
  TEST_ASSERT_EQUAL(0, e.writes);  // nothing is trusted, and nothing says otherwise
  TEST_ASSERT_FALSE(k.store.failed());
  for (int c = 1; c <= 3; ++c) expect_place(e, c, 0, false);
}

void test_it_survives_a_restart() {
  FakeEeprom e;
  Keeper k(e);
  k.store_one(1, 5000, true, 1023);
  k.store_one(2, 0, true);
  k.store_one(3, -77, false);
  TEST_ASSERT_EQUAL(3, e.writes);
  expect_place(e, 1, 5000, true, 1023);
  expect_place(e, 2, 0, true);
  expect_place(e, 3, -77, false);
  k.store_one(1, 5000, true, 0);
  expect_place(e, 1, 5000, true, 0);
  k.store_one(1, 5000, true, 0);
  TEST_ASSERT_EQUAL(4, e.writes);  // the same again writes nothing
  for (int start = 1; start <= 5; ++start) {
    Keeper(e).settle();
    TEST_ASSERT_EQUAL(4 + start, e.writes);  // a start does once
    expect_place(e, 1, 5000, true, 0);
    expect_place(e, 3, -77, false);
  }
}

void test_the_ring_goes_round_and_wears_all_pages_alike() {
  FakeEeprom e;
  std::vector<int> pages(512);
  e.before_write = [&](std::uint16_t address, const std::uint8_t*, std::uint16_t size) {
    TEST_ASSERT_TRUE(address >= kRing && size == PositionStore::kSize);
    ++pages[address / kPage];
  };
  std::int32_t at = 0;
  for (int start = 0; start < 100; ++start) {
    Keeper k(e);
    TEST_ASSERT_EQUAL_INT32(at, k.store.read(1).position);
    for (int i = 0; i < 1 + start % 19; ++i) k.store_one(1, ++at);
  }
  TEST_ASSERT_TRUE(at > 3 * 256);
  const auto [least, most] = std::minmax_element(pages.begin() + 256, pages.end());
  TEST_ASSERT_TRUE(*most - *least <= 1);
}

// What a page can hold after a cut in its write: the rest old, erased, or anything.
enum class Rest { kOld, kErased, kNoise };
constexpr Rest kRests[] = {Rest::kOld, Rest::kErased, Rest::kNoise};

void cut(std::vector<std::uint8_t>& memory, std::uint16_t address, const std::vector<std::uint8_t>& data, int bytes, Rest rest,
         Random& pick) {
  for (int i = 0; i < static_cast<int>(data.size()); ++i) {
    std::uint8_t& b = memory[address + i];
    if (i < bytes) {
      b = data[i];
    } else if (rest != Rest::kOld) {
      b = rest == Rest::kErased ? 0xFF : static_cast<std::uint8_t>(pick(256));
    }
  }
}

// At every byte of a record, everywhere in the ring: the one before or the new one counts, never anything else. Then the
// box goes on, and is cut again.
void test_a_cut_at_every_byte() {
  Random pick{349};
  int cuts = 0;
  for (const int records : {1, 2, 255, 256, 257, 600}) {
    FakeEeprom e;
    Keeper k(e);
    for (int i = 0; i < records; ++i) k.store_one(1, 1000 + i, i % 2 == 0, i % 2 == 0 ? i : -1);
    const Place before = Keeper(e).store.read(1);
    std::uint16_t address = 0;
    std::vector<std::uint8_t> data;
    FakeEeprom written = e;
    written.before_write = [&](std::uint16_t a, const std::uint8_t* d, std::uint16_t n) { address = a, data.assign(d, d + n); };
    Keeper(written).store_one(1, 7, true, 77);
    for (int bytes = 0; bytes <= static_cast<int>(data.size()); ++bytes) {
      for (const Rest rest : kRests) {
        FakeEeprom torn = e;
        cut(torn.memory, address, data, bytes, rest, pick);
        const bool whole = std::equal(data.begin(), data.end(), torn.memory.begin() + address);
        const std::int32_t position = whole ? 7 : before.position;
        const bool trusted = whole || before.trusted;
        const int mscnt = whole ? 77 : before.counted ? before.mscnt : -1;
        expect_place(torn, 1, position, trusted, mscnt);
        Keeper next(torn);
        next.settle();
        expect_place(torn, 1, position, trusted, mscnt);
        if (bytes >= 12 && !whole) {  // the torn record had a number: now it does not count, even if it could be read again
          FakeEeprom healed = torn;
          std::copy(data.begin(), data.end(), healed.memory.begin() + address);
          expect_place(healed, 1, position, trusted, mscnt);
        }
        next.store_one(2, 9);
        expect_place(torn, 1, position, trusted, mscnt);
        expect_place(torn, 2, 9, true);
        ++cuts;
      }
    }
  }
  std::printf("%d cuts of a record\n", cuts);
}

void test_a_write_that_fails() {
  for (const bool refused : {true, false}) {
    for (int fails = 1; fails <= 3; ++fails) {
      FakeEeprom e;
      Keeper k(e);
      k.store_one(1, 100);
      k.put(1, 100, false);
      int left = fails;
      (refused ? e.fail_writes : left) = fails;
      for (int i = 0; i < 100; ++i, ++k.now) {
        const bool was = k.store.on_bus();
        if (!refused) e.protect = left > 0;
        k.store.poll(k.now, true);
        if (was && !k.store.on_bus()) --left;
      }
      TEST_ASSERT_EQUAL(static_cast<int>(fails < 3 ? State::kStored : State::kFailed), static_cast<int>(k.store.state(1)));
      TEST_ASSERT_EQUAL(fails == 3, k.store.failed());
      TEST_ASSERT_FALSE(k.store.failed());
      TEST_ASSERT_TRUE(k.store.settled());
      expect_place(e, 1, 100, fails == 3);
      if (fails < 3) continue;
      e.protect = false;
      k.now += PositionStore::kAgainMs;  // later it tries again
      for (int i = 0; i < 20; ++i) k.store.poll(k.now++, true);
      TEST_ASSERT_EQUAL(static_cast<int>(State::kStored), static_cast<int>(k.store.state(1)));
      TEST_ASSERT_FALSE(k.store.failed());
      expect_place(e, 1, 100, false);
    }
  }
}

// A broken EEPROM is reported once, and tried again every 10 s, or at once for a new move.
void test_an_eeprom_that_stays_broken() {
  FakeEeprom e;
  Keeper k(e);
  e.silent = true;
  k.put(1, 100);
  int reports = 0;
  for (int i = 0; i < 60000; ++i) {
    k.store.poll(k.now++, true);
    reports += k.store.failed();
  }
  TEST_ASSERT_EQUAL(1, reports);
  k.store.try_again();
  TEST_ASSERT_EQUAL(static_cast<int>(State::kPending), static_cast<int>(k.store.state(1)));
  TEST_ASSERT_FALSE(k.store.settled());
  k.settle();
  TEST_ASSERT_TRUE(k.store.failed());
}

// The EEPROM refused record n, so page n still has the one from 256 records ago, and n + 1 was cut. That old one is whole
// and trusted, but it must not count.
void test_an_old_record_behind_a_refused_one() {
  FakeEeprom e;
  Keeper k(e);
  for (int i = 1; i <= 300; ++i) k.store_one(1, i);
  k.store_one(1, 300, false);
  e.fail_writes = 1;
  std::uint16_t address = 0;
  std::vector<std::uint8_t> data;
  FakeEeprom torn = e;
  e.before_write = [&](std::uint16_t a, const std::uint8_t* d, std::uint16_t n) {
    torn = e;
    address = a, data.assign(d, d + n);
  };
  k.store_one(1, 301);
  Random pick{1};
  cut(torn.memory, address, data, 30, Rest::kErased, pick);
  expect_place(torn, 1, 300, false);
}

void test_what_other_firmware_left() {
  Random pick{5};
  for (int round = 0; round < 50; ++round) {
    FakeEeprom e;
    for (std::uint8_t& b : e.memory) b = round == 0 ? 0 : round == 1 ? 0xA5 : static_cast<std::uint8_t>(pick(256));
    for (int c = 1; c <= 3; ++c) expect_place(e, c, 0, false);
    Keeper k(e);
    k.store_one(1, 5);
    expect_place(e, 1, 5, true);
  }
}

// Firmware of the future has moved the motors since: the older record that this one can read must not count.
void test_a_newer_format() {
  FakeEeprom e;
  Keeper k(e);
  k.store_one(1, 5);
  std::uint16_t address = 0;
  e.before_write = [&](std::uint16_t a, const std::uint8_t*, std::uint16_t) { address = a; };
  k.store_one(1, 6);
  std::uint8_t* const p = &e.memory[address];
  p[4] = 2, p[6] = p[7] = 0;
  const std::uint32_t head = crc32(p, 12);
  p[6] = static_cast<std::uint8_t>(head), p[7] = static_cast<std::uint8_t>(head >> 8);
  const std::uint32_t crc = crc32(p, 44);
  for (int i = 0; i < 4; ++i) p[44 + i] = static_cast<std::uint8_t>(crc >> (8 * i));
  expect_place(e, 1, 0, false);
  FakeEeprom torn = e;
  torn.memory[address + 20] ^= 1;  // a cut one leaves the one before, as always
  expect_place(torn, 1, 5, true);
  Keeper(e).settle();
  p[44] ^= 1;  // and it does not count later either
  expect_place(e, 1, 0, false);
}

// The numbers of the records are not known, so a new one could look older than a trusted one: nothing is written.
void test_a_ring_that_cannot_be_read() {
  FakeEeprom e;
  Keeper(e).store_one(1, 5);
  e.silent = true;
  Keeper k(e);
  TEST_ASSERT_TRUE(k.store.failed());
  k.settle();
  TEST_ASSERT_FALSE(k.store.read(1).trusted);
  e.silent = false;
  const int writes = e.writes;
  for (int i = 0; i < 30000; ++i) k.store.poll(k.now++, true);
  k.store.failed();
  k.store.try_again();
  k.store.poll(k.now++, true);
  TEST_ASSERT_TRUE(k.store.failed());
  TEST_ASSERT_EQUAL(static_cast<int>(State::kFailed), static_cast<int>(k.store.state(1)));  // no move
  TEST_ASSERT_EQUAL(writes, e.writes);
  expect_place(e, 1, 5, true);  // no motor has moved
}

void test_only_with_the_axis_settings_it_was_set_with() {
  FakeEeprom e;
  {
    Keeper k(e);
    for (int c = 1; c <= 3; ++c) k.store_one(c, 1000 * c);
  }
  int axis = 0;
  for (std::size_t i = 0; i < kSettingCount; ++i) {
    const Key key = static_cast<Key>(i);
    const SettingDef& d = setting_def(key);
    if (d.type == Type::kText) continue;
    FakeEeprom copy = e;
    Keeper k(copy, [&](Settings& s) { TEST_ASSERT_TRUE(s.set_value(key, d.def == d.max ? d.min : d.max)); });
    for (int c = 1; c <= 3; ++c) {
      TEST_ASSERT_EQUAL_MESSAGE(axis_of(key) != c, k.store.read(c).trusted, d.key);
      TEST_ASSERT_EQUAL_INT32(1000 * c, k.store.read(c).position);
    }
    axis += axis_of(key) != 0;
    k.settle();
    TEST_ASSERT_EQUAL(e.writes + 1, copy.writes);  // also "not trusted"
    if (axis_of(key) != 0) expect_place(copy, axis_of(key), 1000 * axis_of(key), false);  // also with the old ones again
  }
  TEST_ASSERT_TRUE(axis > 20);
}

// ---- the whole box

// The motors stay where they are, and the EEPROM too. The drivers find out by themselves that their supply was off.
std::unique_ptr<Rig> started_again(FakeEeprom& e, const Rig& before, bool safe = false, bool wait = true) {
  auto r = std::make_unique<Rig>(e, safe, wait);
  for (int i = 0; i < 2; ++i) r->motors.driver[i] = before.motors.driver[i];
  return r;
}
void fast(Rig& r) {
  for (const char* c : {"1", "2"}) {
    r.ask(std::string(":52,mot.") + c + ".accel,50000#:52,mot." + c + ".speed,5000#");
  }
}
std::string at(int channel, std::int32_t position) { return "," + std::to_string(channel) + "," + std::to_string(position) + "#"; }

// What the next start finds, without starting the box.
Place found(const FakeEeprom& from, int channel) {
  FakeEeprom e = from;
  e.before_write = nullptr;
  e.busy_polls = 0;
  Settings settings;
  SettingsStore(e).load(settings);
  PositionStore store(e, settings);
  store.load();
  return store.read(channel);
}

// Both at 5000, their settings and positions stored.
void prepare(Rig& r) {
  r.placed();
  fast(r);
  ASK(r, ":23#", "OK#");
  r.run(500);
  for (int c = 1; c <= 2; ++c) TEST_ASSERT_TRUE(found(r.eeprom, c).trusted);
}

void test_a_cut_at_every_moment_of_a_move() {
  FakeEeprom e;
  Rig r(e);
  prepare(r);
  const int writes = e.writes;
  ASK(r, ":71,1,5100#", "OK#");
  int marked = -1, stood = -1, stored = -1, steps_before = 0;
  for (int ms = 0; ms < 1000; ++ms) {
    r.step();
    const std::uint32_t edges = r.steps.edges[0];
    const Place p = found(e, 1);
    TEST_ASSERT_TRUE(found(e, 2).trusted);
    if (!p.trusted && marked < 0) marked = ms, steps_before = static_cast<int>(edges);
    if (edges == 100 && stood < 0) stood = ms;
    if (p.trusted && marked >= 0 && stored < 0) stored = ms;
    TEST_ASSERT_FALSE(edges > 0 && stored < 0 && p.trusted);
    TEST_ASSERT_EQUAL_INT32(stored < 0 ? 5000 : 5100, p.position);  // decision 6
  }
  std::printf("the note after %d ms, stored %d ms after the last step\n", marked, stored - stood);
  TEST_ASSERT_TRUE(marked >= 0 && marked < 10 && steps_before == 0 && stored > stood);
  TEST_ASSERT_EQUAL(writes + 2, e.writes);  // IO-01
  auto next = started_again(e, r);
  next->run(1900);
  ASK(*next, ":70,1#:71,1,5000#", "M,1,5100,,0#OK#");
}

// A move that waits for the motor supply has the note already, so a cut before its first step costs the trust too, and one just
// after a halt there, until the position is stored again. PROTOCOL, "Stored positions".
void test_a_cut_before_the_first_step() {
  for (const bool halted : {false, true}) {
    int longest = 0, after = 0;
    for (int phase = 0; phase < 200; phase += 7) {
      FakeEeprom e;
      Rig r(e);
      prepare(r);
      r.run(static_cast<std::uint32_t>(phase));
      r.motors.shorted = true;  // fault 8
      r.run(320);
      r.motors.shorted = false;
      ASK(r, ":76,1#", "OK#");
      TEST_ASSERT_TRUE(found(e, 1).trusted);
      ASK(r, ":71,1,5010#", "OK#");
      const std::uint32_t edges = r.steps.edges[0];
      int waited = 0;
      for (r.run(5); r.steps.edges[0] == edges && !(halted && waited == 300); ++waited) {
        TEST_ASSERT_TRUE(waited < 3000);
        const Place p = found(e, 1);
        TEST_ASSERT_TRUE(!p.trusted && p.position == 5000);
        r.step();
      }
      longest = std::max(longest, waited);
      if (!halted) continue;
      ASK(r, ":73,1#", "OK#");
      int ms = 0;
      for (; !found(e, 1).trusted; ++ms) {
        TEST_ASSERT_TRUE(ms < 300);
        r.step();
      }
      after = std::max(after, ms);
      TEST_ASSERT_TRUE(r.trusted() && r.position() == 5000 && r.steps.edges[0] == edges);
    }
    if (halted) {
      std::printf("halted before the first step: a cut costs the trust for up to %d ms more\n", after);
    } else {
      std::printf("a cut costs the trust for up to %d ms before the first step\n", longest);
      TEST_ASSERT_TRUE(longest > 1000);
    }
  }
}

void test_at_rest_it_is_trusted_after_a_cut() {
  for (const bool hold : {true, false}) {
    FakeEeprom e;
    auto r = std::make_unique<Rig>(e);
    r->motors.driver[0].relaxes = r->motors.driver[1].relaxes = true;
    r->ask(hold ? ":25#" : ":52,mot.1.hold_ma,0#");
    prepare(*r);
    std::int32_t p = 5000;
    ASK(*r, ":71" + at(1, 5011), "OK#");
    r->finish();
    r->run(500);
    const std::int64_t zero = r->motors.driver[0].shaft - 5011 * 16;
    p = 5011;
    for (int i = 0; i < 20; ++i) {
      const int writes = e.writes;
      r = started_again(e, *r);
      r->run(1900);
      ASK(*r, ":70,1#", "M,1," + std::to_string(p) + ",,0#");
      TEST_ASSERT_EQUAL(writes + 1, e.writes);
      p += 37 * (i % 3) - 31;
      ASK(*r, ":71" + at(1, p), "OK#");
      r->finish();
      // It did not jump, which is 1024. Without current it goes to the nearest full step, before and after.
      TEST_ASSERT_INT64_WITHIN(hold ? 0 : 256, zero + p * 16, r->motors.driver[0].shaft);
      r->run(500);
      TEST_ASSERT_TRUE(r->trusted());
    }
  }
}

void test_a_cut_move_needs_a_sync() {
  FakeEeprom e;
  Rig first(e);
  prepare(first);
  ASK(first, ":71,1,9000#", "OK#");
  first.first_step();
  first.run(100);
  auto r = started_again(e, first);
  r->run(1900);
  ASK(*r, ":70,1#:71,1,5#:70,2#", "M,1,5000,,1#ERR,17#M,1,5000,,0#");
  r = started_again(e, *r);  // a second start does not make it better
  r->run(1900);
  ASK(*r, ":70,1#", "M,1,5000,,1#");
  ASK(*r, ":72,1,10#", "OK#");
  r->finish();
  r->run(500);
  r = started_again(e, *r);
  r->run(1900);
  ASK(*r, ":70,1#:71,1,5#", "M,1,5010,,1#ERR,17#");
  ASK(*r, ":74,1,700#:71,1,710#", "OK#OK#");
  r->finish();
  r->run(500);
  r = started_again(e, *r);
  r->run(1900);
  ASK(*r, ":70,1#:71,1,5#", "M,1,710,,0#OK#");
}

void test_a_loss_of_12_v_with_usb() {
  for (const int away : {1, 20, 150, 2000}) {
    FakeEeprom e;
    Rig first(e);
    prepare(first);
    ASK(first, ":71,1,9000#", "OK#");
    first.first_step();
    first.run(100);
    first.power(false);
    first.run(away);
    first.power(true);
    first.run(1000);
    const std::string position = std::to_string(first.position());
    TEST_ASSERT_TRUE(first.position() > 5000);
    auto r = started_again(e, first);
    r->run(1900);
    ASK(*r, ":70,1#", "M,1," + position + ",,1#");
    ASK(*r, ":74,1,5000#", "OK#");
    r->run(300);
    const int writes = e.writes;
    r->power(false);  // at rest
    r->run(away);
    TEST_ASSERT_EQUAL(writes, e.writes);
    r = started_again(e, *r);
    r->run(1900);
    ASK(*r, ":70,1#", "M,1,5000,,0#");
  }
}

// No step before the EEPROM says that the position is not trusted, whatever happens to the write.
void test_no_step_before_the_note() {
  for (int kind = 0; kind < 6; ++kind) {
    for (int early = 0; early < 420; early += early < 30 ? 1 : 13) {  // after the move before
      FakeEeprom e;
      Rig r(e);
      prepare(r);
      ASK(r, ":71,1,5020#", "OK#");
      r.finish();
      r.run(early);
      if (kind >= 1 && kind <= 3) e.fail_writes = kind;
      if (kind == 4) e.silent = true;
      const std::uint32_t before = r.steps.edges[0];
      const std::int32_t shown = r.position();
      r.host.bytes += kind == 5 ? ":71,1,5040#:23#" : ":71,1,5040#";  // ask() would return after the save only
      bool noted = false;
      for (int ms = 0; ms < 400; ++ms) {
        r.step();
        const Place p = found(e, 1);
        noted = noted || (kind != 4 && !p.trusted && p.position == 5020);
        TEST_ASSERT_TRUE(noted || r.steps.edges[0] == before);
      }
      r.run(300);
      const bool refused = kind == 3 || kind == 4;
      if (kind != 3) TEST_ASSERT_EQUAL_UINT32(before + (refused ? 0 : 20), r.steps.edges[0]);
      TEST_ASSERT_EQUAL_INT32(static_cast<std::int32_t>(shown + (r.steps.edges[0] - before)), r.position());
      TEST_ASSERT_TRUE(r.trusted());
      const std::string status = r.ask(":33#");
      if (kind == 4) TEST_ASSERT_EQUAL_STRING("S,1,4,", status.substr(0, 6).c_str());
      if (kind != 3 && kind != 4) TEST_ASSERT_EQUAL_STRING("S,1,0,", status.substr(0, 6).c_str());
      ASK(r, ":22#", "OK#");  // never blocked for good
    }
  }
}

void test_an_eeprom_that_takes_no_note() {
  FakeEeprom e;
  Rig r(e);
  prepare(r);
  e.silent = true;
  ASK(r, ":71,1,6000#", "OK#");
  r.run(50);
  ASK(r, ":33#:70,1#", "S,1,4,1,0#M,1,5000,,0#");  // the coils are off again
  ASK(r, ":34,0#:72,2,5#", "OK#OK#");
  r.run(50);
  ASK(r, ":33#:70,2#:74,2,7#", "S,1,4,1,0#M,1,5000,,0#OK#");
  r.run(50);
  ASK(r, ":22#", "OK#");
  TEST_ASSERT_EQUAL_UINT32(0, r.steps.edges[0] + r.steps.edges[1]);
  e.silent = false;
  ASK(r, ":34,0#:71,1,5010#", "OK#OK#");
  r.finish();
  r.run(500);
  ASK(r, ":33#:70,1#", "S,1,0,1,0#M,1,5010,,4#");
  auto next = started_again(e, r);
  next->run(1900);
  ASK(*next, ":70,1#:70,2#", "M,1,5010,,0#M,1,7,,0#");
}

// How long the first step waits for the note: from the command, with the motor holding, the eFuse and the drivers looked at
// in any phase, and with a save sent right behind the move.
void test_the_first_step_is_not_late() {
  int most[2] = {}, least[2] = {100000, 100000};
  for (const int saving : {0, 1}) {
    for (int phase = 0; phase < 220; ++phase) {
      FakeEeprom e;
      Rig r(e);
      prepare(r);
      ASK(r, ":71,1,5020#", "OK#");  // now it holds
      r.finish();
      r.run(1000 + phase);
      const std::uint32_t since = r.now, edges = r.steps.edges[0];
      r.host.bytes += saving ? ":71,1,5040#:23#" : ":71,1,5040#";
      while (r.steps.edges[0] == edges) r.step();
      most[saving] = std::max(most[saving], static_cast<int>(r.now - since));
      least[saving] = std::min(least[saving], static_cast<int>(r.now - since));
    }
  }
  std::printf("the first step after %d to %d ms, with a save %d to %d ms\n", least[0], most[0], least[1], most[1]);
}

// If the EEPROM works, `:22#` loses no position; and it never stays refused.
void test_a_restart_waits_for_the_store() {
  int longest = 0;
  for (int kind = 0; kind < 8; ++kind) {
    for (int wait = 0; wait < 500; wait += 3) {
      FakeEeprom e;
      Rig r(e);
      prepare(r);
      ASK(r, kind == 7 ? ":72,1,-20#" : ":71,1,5020#", "OK#");
      r.finish();
      const std::uint32_t since = r.now;
      r.run(wait);
      if (kind == 1) r.power(false);
      if (kind == 2) r.motors.shorted = true;
      if (kind == 3) r.motors.driver[0].trouble = Trouble::kAbsent;
      if (kind == 4) e.silent = true;
      if (kind == 5) r.ask(":52,mot.1.fitted,0#");
      if (kind == 6) r.ask(":74,1,9#");
      while (r.ask(":22#") != "OK#") TEST_ASSERT_TRUE(r.now - since < 2500);
      longest = std::max(longest, static_cast<int>(r.now - since) - wait);
      if (kind == 4) continue;
      auto next = started_again(e, r);
      next->run(100);
      TEST_ASSERT_EQUAL_INT32(r.position(), next->position());
      TEST_ASSERT_EQUAL(r.trusted(), next->trusted());
    }
  }
  std::printf("a restart was refused for up to %d ms\n", longest);
}

// The moment a position is safe, over all moments of the measurements, and with a save.
void test_how_long_until_it_is_stored() {
  for (const bool saving : {false, true}) {
    int most = 0, least = 100000;
    for (int phase = 0; phase < 200; ++phase) {
      FakeEeprom e;
      e.busy_polls = 1;
      Rig r(e);
      prepare(r);
      r.run(phase);
      ASK(r, ":71,1,5020#", "OK#");
      r.first_step();
      while (r.steps.edges[0] < 20) r.step();
      const std::uint32_t since = r.now;
      if (saving) r.run(phase), r.ask(":23#");
      while (!found(e, 1).trusted) r.step();
      most = std::max(most, static_cast<int>(r.now - since));
      least = std::min(least, static_cast<int>(r.now - since));
    }
    std::printf("stored %d to %d ms after the last step%s\n", least, most, saving ? ", with a save" : "");
    TEST_ASSERT_TRUE(most <= (saving ? 550 : 350));
  }
}

// A loss, a reset of the driver or a fault after the end, before it is sure.
void test_what_happens_just_after_a_move() {
  for (int kind = 0; kind < 4; ++kind) {
    for (int wait = 0; wait < 420; wait += 3) {
      FakeEeprom e;
      Rig r(e);
      prepare(r);
      ASK(r, ":71,1,5020#", "OK#");
      while (r.steps.edges[0] < 20) r.step();
      r.run(wait);
      if (kind == 0) r.power(false), r.run(5), r.power(true);
      if (kind == 1) r.power(false), r.run(400), r.power(true);
      if (kind == 2) r.motors.driver[0].reset();
      if (kind == 3) r.motors.shorted = true;
      for (int ms = 0; ms < 1500; ++ms) {
        r.step();
        // While the box still doubts, or has lost it, the EEPROM never says otherwise.
        if (ms > 600) TEST_ASSERT_EQUAL(r.control.poll_positions(r.now, false) || r.trusted(), found(e, 1).trusted);
      }
      TEST_ASSERT_EQUAL_INT32(5020, found(e, 1).position);
    }
  }
}

void test_safe_mode_touches_nothing() {
  FakeEeprom e;
  Rig first(e);
  prepare(first);
  const int writes = e.writes, reads = e.reads;
  auto r = started_again(e, first, true);
  r->run(500);
  ASK(*r, ":70,1#:74,1,5#:52,mot.1.usteps,32#:24#", "M,0,0,,1#ERR,19#OK#OK#");
  r->run(11000);
  ASK(*r, ":22#", "OK#");
  TEST_ASSERT_EQUAL(writes, e.writes);
  TEST_ASSERT_EQUAL(reads, e.reads);
  r = started_again(e, *r);
  r->run(1900);
  ASK(*r, ":70,1#", "M,1,5000,,0#");
}

void test_settings_and_the_stored_position() {
  const auto start = [](FakeEeprom& e, Rig& before) {
    auto r = started_again(e, before);
    r->run(1900);
    return r;
  };
  {  // changed and lost with the power: a restart does not bring the trust back
    FakeEeprom e;
    Rig r(e);
    prepare(r);
    ASK(r, ":52,mot.1.max,9000#", "OK#");
    r.run(50);
    ASK(*start(e, r), ":51,mot.1.max#:70,1#:70,2#", "10000#M,1,5000,,1#M,1,5000,,0#");
  }
  {  // changed and changed back
    FakeEeprom e;
    Rig r(e);
    prepare(r);
    ASK(r, ":52,mot.1.fitted,0#:52,mot.1.fitted,1#", "OK#OK#");
    r.run(50);
    ASK(*start(e, r), ":70,1#", "M,1,5000,,1#");
  }
  for (const bool saved : {false, true}) {  // changed, and set again
    FakeEeprom e;
    Rig r(e);
    prepare(r);
    ASK(r, ":52,mot.1.usteps,32#:74,1,5000#", "OK#OK#");
    if (saved) ASK(r, ":23#", "OK#");
    r.run(50);
    auto next = start(e, r);
    ASK(*next, ":70,1#", saved ? "M,1,5000,,0#" : "M,1,5000,,1#");
    next->ask(":52,mot.1.usteps,32#:23#");
    next->run(50);
    ASK(*start(e, *next), ":70,1#", saved ? "M,1,5000,,0#" : "M,1,5000,,1#");
  }
  {  // both copies of the settings are damaged
    FakeEeprom e;
    Rig r(e);
    prepare(r);
    for (const std::uint16_t a : SettingsStore::kAddress[0]) std::fill_n(e.memory.begin() + a, 16, std::uint8_t{0});
    auto next = start(e, r);
    ASK(*next, ":70,1#:52,mot.1.fitted,1#", "M,0,5000,,1#OK#");
    next->run(1700);
    ASK(*next, ":70,1#", "M,1,5000,,1#");
  }
}

// A profile with other microsteps for motor 1 is stored, and the power is cut at any byte of any page: the old profile with
// the trusted position, or the new one without.
void test_a_cut_while_a_profile_is_stored() {
  FakeEeprom e;
  Rig r(e);
  prepare(r);
  Settings profile;
  std::string load = ":54,New,1#";
  for (const auto& [key, name, value] : {std::tuple{Key::mot_1_fitted, "mot.1.fitted", 1}, {Key::mot_2_fitted, "mot.2.fitted", 1},
                                         {Key::mot_1_usteps, "mot.1.usteps", 32}}) {
    TEST_ASSERT_TRUE(profile.set_value(key, value));
    load += ":52," + std::string(name) + "," + std::to_string(value) + "#";
  }
  ASK(r, load, "OK#OK#OK#OK#");
  Random noise{55};
  int old_ones = 0, new_ones = 0, pages = 0;
  const auto check = [&](const FakeEeprom& from) {
    FakeEeprom copy = from;
    copy.before_write = nullptr;
    copy.busy_polls = 0;
    Settings loaded;
    SettingsStore(copy).load(loaded);
    const bool old = loaded.value(Key::mot_1_usteps) == 16;
    ++(old ? old_ones : new_ones);
    TEST_ASSERT_EQUAL_INT32(5000, found(from, 1).position);
    TEST_ASSERT_TRUE(old || !found(from, 1).trusted);
    TEST_ASSERT_TRUE(found(from, 2).trusted);
    return old;
  };
  e.before_write = [&](std::uint16_t address, const std::uint8_t* data, std::uint16_t size) {
    ++pages;
    const std::vector<std::uint8_t> all(data, data + size);
    for (int bytes = 0; bytes <= size; ++bytes) {
      for (const Rest rest : kRests) {
        FakeEeprom torn;
        torn.memory = e.memory;
        cut(torn.memory, address, all, bytes, rest, noise);
        check(torn);
      }
    }
  };
  char crc[9];
  std::snprintf(crc, sizeof crc, "%08X", static_cast<unsigned>(profile_crc(profile)));
  ASK(r, std::string(":55,") + crc + "#", "OK#");
  r.run(100);
  TEST_ASSERT_FALSE(check(e));
  std::printf("%d pages, %d cuts with the old profile, %d with the new one\n", pages, old_ones, new_ones);
  TEST_ASSERT_TRUE(old_ones > 100 && new_ones > 100);
  auto next = started_again(e, r);
  next->run(1900);
  ASK(*next, ":70,1#:52,mot.1.usteps,16#", "M,1,5000,,1#OK#");  // nor with the old value again
  ASK(*next, ":23#", "OK#");
  next = started_again(e, *next);
  next->run(1900);
  ASK(*next, ":70,1#:70,2#", "M,1,5000,,1#M,1,5000,,0#");
}

// A disturbance on the step line, seen after the move or at rest.
void test_the_counter_of_the_driver() {
  for (int usteps = 1; usteps <= 256; usteps *= 2) {
    for (const int extra : {-1, 0, 1, 2}) {
      for (const bool snaps : {false, true}) {
        for (int when = 0; when < 3; ++when) {  // in the move, at rest, while the box is off
          FakeEeprom e;
          auto r = std::make_unique<Rig>(e);
          r->motors.driver[0].snaps = snaps;
          prepare(*r);
          ASK(*r, ":52,mot.1.usteps," + std::to_string(usteps) + "#:23#", "OK#OK#");
          ASK(*r, ":74,1,5000#:71,1,5003#", "OK#OK#");
          r->finish();
          r->run(500);
          TEST_ASSERT_TRUE_MESSAGE(r->trusted(), std::to_string(usteps).c_str());
          const auto disturb = [&] {
            for (int i = 0; i < std::abs(extra); ++i) r->motors.driver[0].pulse(extra < 0, r->motors.enabled);
          };
          if (when == 0) {
            ASK(*r, ":71,1,5030#", "OK#");
            r->first_step();
            r->run(1);
            disturb();
            r->finish();
          } else if (when == 1) {
            disturb();
          } else {
            // The driver keeps its supply and its registers.
            r = started_again(e, *r);
            r->motors.driver[0].retain_ms = r->motors.driver[0].retain_on_ms = 100000;
            disturb();
          }
          r->run(1500);
          const std::string what = std::to_string(usteps) + " microsteps, " + std::to_string(extra) + " more, " + std::to_string(when);
          TEST_ASSERT_EQUAL_MESSAGE(extra == 0, r->trusted(), what.c_str());
          TEST_ASSERT_EQUAL_INT32(when == 0 ? 5030 : 5003, r->position());
          TEST_ASSERT_EQUAL_MESSAGE(extra == 0, found(e, 1).trusted, what.c_str());
          ASK(*r, ":74,1,40#", "OK#");
          r->run(500);
          TEST_ASSERT_TRUE_MESSAGE(r->trusted() && found(e, 1).trusted, what.c_str());
        }
      }
    }
  }
}

// The trust is lost while the EEPROM takes nothing, and the box starts again with an EEPROM that works. What comes back?
void test_a_lost_trust_that_was_not_stored() {
  struct Case {
    const char* what;
    const char* commands;  // or a disturbance of the step line at rest
    int pulses;
    bool in_move, kept;    // the driver kept its supply over the restart
    bool trusted;          // after the restart
    std::int64_t off;      // where the motor is after the next move, in 1/256 of a full step
  };
  const Case cases[] = {
      {"counter after a move", "", 1, true, false, false, 0},
      {"counter after a move, driver kept", "", 1, true, true, false, 0},
      {"counter at rest, 1 step", "", 1, false, false, true, 0},
      {"counter at rest, 31 steps", "", 31, false, false, true, 0},
      {"counter at rest, 33 steps", "", 33, false, false, true, 1024},
      {"counter at rest, 1 step, driver kept", "", 1, false, true, false, 0},
      {"counter at rest, 33 steps, driver kept", "", 33, false, true, false, 0},
      {"fitted", ":52,mot.1.fitted,0#", 0, false, false, true, 0},
      {"fitted and back", ":52,mot.1.fitted,0#:52,mot.1.fitted,1#", 0, false, false, true, 0},
      {"usteps", ":52,mot.1.usteps,32#", 0, false, false, true, 0},
      {"defaults", ":24#", 0, false, false, true, 0},
  };
  for (const Case& c : cases) {
    FakeEeprom e;
    auto r = std::make_unique<Rig>(e);
    prepare(*r);
    ASK(*r, ":71,1,5010#", "OK#");
    r->finish();
    r->run(500);
    const std::int64_t zero = r->motors.driver[0].shaft - 5010 * 16;
    if (c.in_move) {
      ASK(*r, ":71,1,5100#", "OK#");
      r->first_step();
    }
    e.silent = true;
    for (int i = 0; i < c.pulses; ++i) r->motors.driver[0].pulse(false, r->motors.enabled);
    r->ask(c.commands);
    r->finish();
    r->run(1500);
    TEST_ASSERT_FALSE_MESSAGE(r->trusted(), c.what);
    TEST_ASSERT_EQUAL_STRING_MESSAGE("S,1,4,", r->ask(":33#").substr(0, 6).c_str(), c.what);
    e.silent = false;
    r = started_again(e, *r);
    if (c.kept) r->motors.driver[0].retain_ms = r->motors.driver[0].retain_on_ms = 100000;
    r->run(1900);
    TEST_ASSERT_EQUAL_MESSAGE(c.trusted, r->trusted(), c.what);
    if (!c.trusted) continue;
    ASK(*r, ":71,1,5020#", "OK#");
    r->finish();
    r->run(500);
    TEST_ASSERT_EQUAL_INT64_MESSAGE(zero + 5020 * 16 + c.off, r->motors.driver[0].shaft, c.what);
  }
}

// The same for a corrected position, a change that was saved, and a power cut before the loss of trust is stored.
void test_a_correction_that_was_not_stored() {
  const auto after = [](const char* commands, int fails, int wait, const char* then) {
    FakeEeprom e;
    Rig first(e);
    prepare(first);
    e.fail_writes = fails;
    first.board.sent.clear();
    first.host.bytes += commands;
    first.run(wait);
    e.fail_writes = 0;
    if (*then != 0) ASK(first, then, "OK#");
    auto r = started_again(e, first);
    r->run(1900);
    return r->ask(":70,1#");
  };
  TEST_ASSERT_EQUAL_STRING("M,1,5000,,0#", after(":74,1,70#", 3, 100, "").c_str());  // the old one is back, and trusted
  TEST_ASSERT_EQUAL_STRING("M,1,70,,0#", after(":74,1,70#", 0, 100, "").c_str());
  TEST_ASSERT_EQUAL_STRING("M,1,5000,,1#", after(":52,mot.1.usteps,32#", 3, 100, ":23#").c_str());
  TEST_ASSERT_EQUAL_STRING("M,1,5000,,0#", after(":74,1,70#", 0, 1, "").c_str());
  TEST_ASSERT_EQUAL_STRING("M,1,5000,,0#", after(":52,mot.1.usteps,32#", 0, 1, "").c_str());
}

// ---- the record of every start: what it found is trusted only if the EEPROM can be written

void test_the_first_record_of_a_start() {
  const auto cut_move = [](FakeEeprom& e) {
    Rig r(e);
    prepare(r);
    ASK(r, ":71,1,5100#", "OK#");
    r.first_step();
    r.run(10);
  };
  // After a cut move, any number of starts, and a cut at every byte of their record: motor 1 is never trusted, motor 2 always.
  FakeEeprom e;
  cut_move(e);
  Random noise{3};
  int records = 0;
  for (int start = 0; start < 300; ++start) {  // more than once round the ring
    const int writes = e.writes;
    e.before_write = [&](std::uint16_t address, const std::uint8_t* data, std::uint16_t size) {
      ++records;
      const std::vector<std::uint8_t> all(data, data + size);
      for (int bytes = 0; bytes <= size; bytes += start < 3 ? 1 : 17) {
        for (const Rest rest : kRests) {
          FakeEeprom torn;
          torn.memory = e.memory;
          cut(torn.memory, address, all, bytes, rest, noise);
          TEST_ASSERT_FALSE(found(torn, 1).trusted);
          TEST_ASSERT_TRUE(found(torn, 2).trusted);
          TEST_ASSERT_EQUAL_INT32(5000, found(torn, 1).position);
        }
      }
    };
    Rig r(e);
    r.run(start < 3 ? 1200 : 30);
    e.before_write = nullptr;
    TEST_ASSERT_EQUAL(writes + 1, e.writes);
    TEST_ASSERT_FALSE(r.trusted(1));
    TEST_ASSERT_TRUE(r.trusted(2));
  }
  TEST_ASSERT_EQUAL(300, records);
  // Also if nothing is trusted, but not into an EEPROM without a record.
  Rig all(e);
  ASK(all, ":52,mot.2.max,9000#", "OK#");
  all.run(50);
  const int writes = e.writes;
  Rig(e).run(1900);
  TEST_ASSERT_EQUAL(writes + 1, e.writes);
  FakeEeprom blank;
  Rig(blank).run(1900);
  TEST_ASSERT_EQUAL(0, blank.writes);
}

// The note that motor 1 moves was cut, is only just readable at the next start, and not at the one after that. In between the
// motor moved. Then the older record, which trusts it, must not count.
void test_a_record_that_is_only_just_readable() {
  FakeEeprom e;
  std::uint16_t weak = 0;
  {
    Rig r(e);
    prepare(r);
    ASK(r, ":52,mot.2.max,9000#", "OK#");  // so that nothing else is trusted
    r.run(50);
    e.before_write = [&](std::uint16_t address, const std::uint8_t*, std::uint16_t) { weak = address; };
    ASK(r, ":71,1,5100#", "OK#");
    while (weak == 0) r.step();
    e.before_write = nullptr;
    TEST_ASSERT_EQUAL_UINT32(0, r.steps.edges[0]);
  }
  Rig r(e);
  r.run(1900);
  TEST_ASSERT_FALSE(r.trusted());
  ASK(r, ":72,1,300#", "OK#");
  r.first_step();
  r.run(20);
  TEST_ASSERT_TRUE(r.steps.edges[0] > 0);
  e.memory[weak + 20] ^= 0x10;
  TEST_ASSERT_FALSE(found(e, 1).trusted);
}

// PROTOCOL, "Stored positions": what `:22#` answers, and what is there after it, by itself and without a power cut.
void test_a_restart_with_a_broken_eeprom() {
  const auto restart = [](Rig& r, int most) {
    int ms = 0;
    for (; r.ask(":22#") != "OK#"; ++ms) TEST_ASSERT_TRUE(ms < most);
    return ms;
  };
  const auto next = [](FakeEeprom& e, const Rig& before) {
    e.fail_writes = 0;
    e.protect = false;
    auto r = started_again(e, before);
    r->run(1900);
    return r->ask(":33#:70,1#");
  };
  for (const bool powered : {true, false}) {
    for (const bool works_again : {false, true}) {  // before `:22#`, but the next try is 10 s away
      {  // the first record of a start fails
        FakeEeprom e;
        Rig first(e);
        prepare(first);
        e.protect = true;  // takes its time, unlike a refused write
        auto r = started_again(e, first, false, false);
        if (!powered) r->power(false), r->seen = false;
        // The three tries, seen from outside: trusted and no restart, then neither.
        int tries = 0;
        r->host.bytes = ":32#";
        do r->step();
        while (!r->host.bytes.empty() || r->board.sent.empty());
        for (r->host.bytes = ":70,2#:22#", r->board.sent.clear(); tries < 200; ++tries) {
          r->step();
          if (r->board.sent.find("OK#") != std::string::npos) break;
          if (!r->host.bytes.empty()) continue;
          const std::string answers = std::string(powered ? "M,1" : "M,0") + ",5000,,0#ERR,8#";
          TEST_ASSERT_TRUE_MESSAGE(r->board.sent.empty() || r->board.sent == answers, r->board.sent.c_str());
          r->board.sent.clear();
          r->host.bytes = ":70,2#:22#";
        }
        std::printf("a start that can store nothing gives up after %d ms\n", tries);
        TEST_ASSERT_TRUE(tries > 3 * 6 && tries < 200);
        r->run(1500);
        TEST_ASSERT_FALSE(r->trusted());
        if (works_again) e.protect = false, r->run(500);
        ASK(*r, ":22#", "OK#");
        TEST_ASSERT_EQUAL_STRING("S,1,0,1,0#M,1,5000,,0#", next(e, *r).c_str());
      }
      {  // a correction fails
        FakeEeprom e;
        Rig r(e);
        prepare(r);
        if (!powered) r.power(false), r.run(200);
        e.fail_writes = 1000;
        TEST_ASSERT_EQUAL_STRING("OK#ERR,8#", r.ask(":74,1,70#:22#").c_str());
        restart(r, 60);
        if (works_again) e.fail_writes = 0, r.run(500);
        ASK(r, ":22#", "OK#");
        TEST_ASSERT_EQUAL_STRING("S,1,0,1,0#M,1,5000,,0#", next(e, r).c_str());
      }
      {  // after 10 s it is stored, and nothing comes back
        FakeEeprom e;
        Rig r(e);
        prepare(r);
        if (!powered) r.power(false), r.run(200);
        e.fail_writes = 1000;
        ASK(r, ":74,1,70#", "OK#");
        r.run(100);
        e.fail_writes = 0;
        r.run(10100);
        ASK(r, ":22#", "OK#");
        TEST_ASSERT_EQUAL_STRING("S,1,0,1,0#M,1,70,,0#", next(e, r).c_str());
      }
    }
  }
  {  // the end of a move fails: the note that the motor moves is there
    FakeEeprom e;
    Rig r(e);
    prepare(r);
    ASK(r, ":71,1,5020#", "OK#");
    r.first_step();
    e.fail_writes = 1000;
    r.finish();
    TEST_ASSERT_TRUE(restart(r, 450) > 0);
    TEST_ASSERT_EQUAL_STRING("S,1,4,", r.ask(":33#").substr(0, 6).c_str());
    TEST_ASSERT_TRUE(r.trusted());
    TEST_ASSERT_EQUAL_STRING("S,1,0,1,0#M,1,5000,,1#", next(e, r).c_str());
  }
}

// A `:74` that could not be stored: when the box tries again, and when error 4 comes again after it was cleared.
void test_the_tries_after_a_failed_sync() {
  for (const bool powered : {true, false}) {
    FakeEeprom e;
    Rig r(e);
    prepare(r);
    if (!powered) r.power(false), r.run(300);
    e.fail_writes = 1000;
    int tried = 0;
    const auto tries = [&] {
      const int n = 1000 - e.fail_writes - tried;
      tried += n;
      return n;
    };
    const auto error = [&] { return r.ask(":33#").substr(4, 1); };
    ASK(r, ":74,1,70#", "OK#");
    r.run(200);
    TEST_ASSERT_EQUAL(3, tries());
    TEST_ASSERT_EQUAL_STRING("4", error().c_str());
    for (int i = 0; i < 3; ++i) {  // the same again
      ASK(r, ":34,0#:74,1,70#", "OK#OK#");
      r.run(500);
      TEST_ASSERT_EQUAL(0, tries());
      TEST_ASSERT_EQUAL_STRING("0", error().c_str());
    }
    for (int i = 0; i < 3; ++i) {  // by itself
      r.run(i == 0 ? 8800 : 10050);
      TEST_ASSERT_EQUAL(1, tries());
      TEST_ASSERT_EQUAL_STRING("0", error().c_str());
    }
    ASK(r, ":74,1,71#", "OK#");  // another one
    r.run(200);
    TEST_ASSERT_EQUAL(3, tries());
    TEST_ASSERT_EQUAL_STRING("4", error().c_str());
    ASK(r, ":34,0#:23#", "OK#ERR,4#");
    e.fail_writes = 0;
    ASK(r, ":23#", "OK#");  // a save stores no position
    TEST_ASSERT_EQUAL_INT32(5000, found(e, 1).position);
    r.run(10100);
    TEST_ASSERT_EQUAL_INT32(71, found(e, 1).position);
    TEST_ASSERT_TRUE(found(e, 1).trusted);
  }
}

// 12 V is pulled in a move without USB: the box runs on for some milliseconds. The number is that from before the move or the
// steps sent, and never trusted.
void test_the_last_milliseconds_of_the_box() {
  int before = 0, sent = 0;
  for (int at = 1; at < 200; at += 13) {
    for (int left = 0; left < 130; left += left < 15 ? 1 : 9) {
      FakeEeprom e;
      Rig r(e);
      prepare(r);
      ASK(r, ":71,1,9000#", "OK#");
      r.first_step();
      r.run(at);
      r.power(false);
      r.run(left);
      const Place p = found(e, 1);
      TEST_ASSERT_FALSE(p.trusted);
      if (p.position == 5000) {
        ++before;
        continue;
      }
      ++sent;
      TEST_ASSERT_EQUAL_INT32(r.position(), p.position);
    }
  }
  std::printf("12 V pulled in a move: %d times the position before it, %d times the steps sent\n", before, sent);
  TEST_ASSERT_TRUE(before > 0 && sent > 0);
}

void test_the_whole_box_with_a_ring_that_cannot_be_read() {
  FakeEeprom e;
  Rig first(e);
  prepare(first);
  const int writes = e.writes;
  for (const bool powered : {true, false}) {
    e.fail_reads_from = kRing;
    auto r = started_again(e, first);
    if (!powered) r->power(false), r->seen = false;
    r->run(1900);
    const char* off = powered ? "S,1,4,1,0#" : "S,1,4,0,0#";
    ASK(*r, ":33#", off);
    ASK(*r, ":70,1#", powered ? "M,1,0,,1#" : "M,0,0,,1#");
    ASK(*r, ":74,1,70#:71,1,5#", powered ? "ERR,4#ERR,17#" : "ERR,4#ERR,19#");
    ASK(*r, ":74,1,-1#:74,3,1#", "ERR,7#ERR,19#");
    ASK(*r, ":72,1,5#", powered ? "OK#" : "ERR,19#");
    r->finish();
    r->run(500);
    e.fail_reads_from = 0x10000;  // too late: only a start reads
    ASK(*r, ":74,1,70#", "ERR,4#");
    r->run(11000);
    ASK(*r, ":34,0#:74,1,70#", "OK#ERR,4#");
    TEST_ASSERT_EQUAL_UINT32(0, r->steps.edges[0]);
    ASK(*r, ":22#", "OK#");
    TEST_ASSERT_EQUAL(writes, e.writes);
  }
  auto r = started_again(e, first);
  r->run(1900);
  ASK(*r, ":70,1#:71,1,5010#", "M,1,5000,,0#OK#");
}

// A driver is reset just before the write of GCONF that lets current into its coils while the drivers are enabled, and then
// does not answer. The motor has jumped, but bit 0 cannot come before the driver answers (PROTOCOL, "One exception").
void test_a_jump_that_nobody_has_seen_yet() {
  int open[3] = {}, jumps = 0, most = 0;
  for (int kind = 0; kind < 2; ++kind) {        // the first move after a loss of 12 V, or a new mode at rest
    for (int place = 0; place < 64; ++place) {  // MSCNT, at 16 microsteps
      const auto prepared = [&](FakeEeprom& e) {
        auto r = std::make_unique<Rig>(e);
        prepare(*r);
        ASK(*r, ":71,1," + std::to_string(5064 + place) + "#", "OK#");
        r->finish();
        r->run(1500);
        if (kind == 0) {
          r->power(false);
          r->run(300);
          r->power(true);
          r->run(1500);
        }
        ASK(*r, ":71,2,5010#", "OK#");  // it holds, so the drivers are enabled
        r->finish();
        r->run(1500);
        TEST_ASSERT_TRUE(r->motors.enabled && r->trusted(1));
        return r;
      };
      const std::string command = kind == 0 ? ":71,1,5200#" : ":52,mot.1.mode,1#";
      int at = 0;  // the millisecond with that write
      {
        FakeEeprom e;
        auto r = prepared(e);
        const std::uint32_t before = r->motors.driver[0].reg[0x00];
        r->host.bytes = command;
        for (; r->motors.driver[0].reg[0x00] == before && at < 100; ++at) r->step();
        TEST_ASSERT_TRUE(at > 1 && at < 100);
      }
      for (int after = 0; after < 400; after += after < 30 ? 1 : 37) {  // the restart, by a power cut or `:22#`
        FakeEeprom e;
        auto r = prepared(e);
        auto& driver = r->motors.driver[0];
        const std::int64_t stood = driver.shaft;
        r->host.bytes = command;
        r->run(at - 1);
        driver.reset();
        r->step();
        driver.trouble = Trouble::kAbsent;
        r->run(1 + after);
        const int jump = static_cast<int>(std::abs(driver.shaft - stood));
        most = std::max(most, jump);
        if (jump == 0) continue;
        ++jumps;
        if (found(e, 1).trusted) {
          open[kind] = std::max(open[kind], after + 1);
          continue;
        }
        const bool command_too = after > 30;
        if (command_too) while (r->ask(":22#") != "OK#") r->step();
        driver.trouble = Trouble::kNone;
        auto next = started_again(e, *r);
        next->run(1900);
        TEST_ASSERT_FALSE(next->trusted(1));
        TEST_ASSERT_TRUE(next->trusted(2));
      }
    }
  }
  std::printf("%d jumps of up to %d/256; still trusted in the EEPROM for %d ms (a move) and %d ms (a new mode)\n", jumps, most, open[0], open[1]);
}

// How long after such a jump a power cut still finds the old record, with and without a save right behind the command. And
// `:22#` in every millisecond: it waits for the record, so the position is not trusted after it.
void test_the_gap_after_a_jump() {
  int gap[2][2] = {}, refused = 0, accepted = 0;
  for (const bool mode : {false, true}) {
    for (const bool save : {false, true}) {
      const std::string command = std::string(mode ? ":52,mot.1.mode,1#" : ":71,1,5200#") + (save ? ":23#" : "");
      for (int phase = 0; phase < 200; phase += 7) {
        const auto prepared = [&](FakeEeprom& e) {
          auto r = std::make_unique<Rig>(e);
          prepare(*r);
          ASK(*r, ":71,1,5080#", "OK#");
          r->finish();
          r->run(1500);
          if (!mode) r->power(false), r->run(300), r->power(true), r->run(1500);
          ASK(*r, ":71,2,5010#", "OK#");
          r->finish();
          r->run(1500 + phase);
          r->host.bytes = command;
          return r;
        };
        int at = 0;
        {
          FakeEeprom e;
          auto r = prepared(e);
          const std::uint32_t before = r->motors.driver[0].reg[0x00];
          for (; r->motors.driver[0].reg[0x00] == before && at < 400; ++at) r->step();
          TEST_ASSERT_TRUE(at > 1 && at < 400);
        }
        for (int asked = -1; asked < 260; asked += asked < 12 ? 1 : 31) {  // -1: no `:22#`
          FakeEeprom e;
          auto r = prepared(e);
          auto& driver = r->motors.driver[0];
          const std::int64_t stood = driver.shaft;
          r->run(at - 1);
          driver.reset();
          r->step();
          driver.trouble = Trouble::kAbsent;
          int ms = 0;
          if (asked < 0) {
            while (found(e, 1).trusted && ms < 1000) r->step(), ++ms;
            gap[mode][save] = std::max(gap[mode][save], ms);
            r->step();
            TEST_ASSERT_TRUE(ms < 1000 && driver.shaft != stood);
            continue;
          }
          r->run(asked);
          r->board.sent.clear();
          while (r->ask(":22#").find("ERR,8#") != std::string::npos) {
            ++refused;
            TEST_ASSERT_TRUE(++ms < 2000);
          }
          ++accepted;
          TEST_ASSERT_TRUE(driver.shaft != stood);
          driver.trouble = Trouble::kNone;
          auto next = started_again(e, *r);
          next->run(1900);
          TEST_ASSERT_FALSE(next->trusted(1));
        }
      }
    }
  }
  std::printf("after a jump the record comes after %d ms (move), %d (with a save), %d (new mode), %d (with a save); :22# %d times refused, %d accepted\n",
              gap[0][0], gap[0][1], gap[1][0], gap[1][1], refused, accepted);
}

// The same silence without a reset: the motor did not jump, so once the driver answers the position is trusted again, also in
// the EEPROM.
void test_a_silence_without_a_jump() {
  for (const int silent : {5, 20, 50, 1000}) {
    for (int begin = 0; begin < 45; ++begin) {
      FakeEeprom e;
      Rig r(e);
      prepare(r);
      ASK(r, ":71,2,5010#", "OK#");
      r.finish();
      r.run(1500);
      r.host.bytes = ":52,mot.1.mode,1#:71,1,5200#";
      r.run(begin);
      r.motors.driver[0].trouble = Trouble::kAbsent;
      r.run(silent);
      r.motors.driver[0].trouble = Trouble::kNone;
      r.run(1500);
      r.ask(":76,1#");
      r.run(3000);
      r.finish();
      r.run(1000);
      const std::int32_t at = r.position();
      TEST_ASSERT_TRUE(at == 5000 || at == 5200 || !r.trusted());
      TEST_ASSERT_EQUAL(r.trusted(), found(e, 1).trusted);
      if (r.steps.edges[0] == 0) TEST_ASSERT_TRUE(r.trusted());
    }
  }
}

// The position was set before the box had read the driver, here without 12 V: then nobody knows how the motor stands to it.
void test_a_position_set_before_the_driver_was_read() {
  FakeEeprom e;
  Rig first(e);
  prepare(first);
  ASK(first, ":71,1,9000#", "OK#");
  first.first_step();
  first.run(103);
  auto r = started_again(e, first);
  r->power(false), r->seen = false;
  r->run(50);
  ASK(*r, ":74,1,70#", "OK#");
  r->run(100);
  const std::int64_t shaft = r->motors.driver[0].shaft;
  r = started_again(e, *r);
  r->run(1900);
  TEST_ASSERT_TRUE(r->trusted());
  ASK(*r, ":71,1,80#", "OK#");
  r->finish();
  const std::int64_t jump = r->motors.driver[0].shaft - shaft - 10 * 16;
  std::printf("a jump of %d/256 of a full step\n", static_cast<int>(jump));
  TEST_ASSERT_TRUE(jump != 0 && std::abs(jump) <= 512);
}

void test_a_start_with_an_eeprom_that_takes_nothing() {
  int accepted = 0, refused = 0;
  for (const bool powered : {true, false}) {
    for (int wait = 0; wait < 60; ++wait) {  // when the command comes: before, while and after the three tries
      for (const std::string command : {"", ":71,1,5010#", ":74,1,70#"}) {
        const bool sets = command.substr(0, 3) == ":74";
        for (const int fails : {0, 1, 2, 3, 1000}) {
          FakeEeprom e;
          Rig first(e);
          prepare(first);
          e.fail_writes = fails;
          e.protect = fails == 1000;  // takes its time, unlike a refused write
          if (e.protect) e.fail_writes = 0;
          auto r = started_again(e, first, false, false);
          if (!powered) r->power(false), r->seen = false;
          r->run(wait);
          std::string answer = r->ask(":32#" + command);  // as a program does after a start
          answer.erase(0, answer.find('#') + 1);
          r->run(2200);
          if (!command.empty()) (answer == "OK#" ? accepted : refused) += 1;
          const bool failed = fails >= 3;
          const std::string what = command + " after " + std::to_string(wait) + ", " + std::to_string(fails) + " fail";
          const std::uint32_t edges = r->steps.edges[0];
          if (fails == 1000) {
            // The error shows, and only a position set after that is trusted, until the next start.
            TEST_ASSERT_EQUAL_STRING_MESSAGE("S,1,4,", r->ask(":33#").substr(0, 6).c_str(), what.c_str());
            TEST_ASSERT_FALSE_MESSAGE(r->trusted(2), what.c_str());
            TEST_ASSERT_EQUAL_MESSAGE(5000, r->position(2), what.c_str());
            TEST_ASSERT_EQUAL_MESSAGE(0, edges, what.c_str());
            TEST_ASSERT_TRUE_MESSAGE(sets || !r->trusted(1), what.c_str());
            if (command.empty()) ASK(*r, ":71,1,5010#", powered ? "ERR,17#" : "ERR,19#");
            e.protect = false;  // it works again, too late: that nothing is trusted is stored now
            r->run(10100);
            TEST_ASSERT_FALSE_MESSAGE(found(e, 2).trusted, what.c_str());
          } else if (!failed) {
            TEST_ASSERT_EQUAL_STRING_MESSAGE("S,1,0,", r->ask(":33#").substr(0, 6).c_str(), what.c_str());
            TEST_ASSERT_TRUE_MESSAGE(r->trusted(1) && r->trusted(2) && found(e, 1).trusted && found(e, 2).trusted, what.c_str());
            if (answer == "OK#") {
              TEST_ASSERT_EQUAL_MESSAGE(sets ? 70 : 5010, r->position(), what.c_str());
              TEST_ASSERT_EQUAL_MESSAGE(sets ? 0 : 10, edges, what.c_str());
            }
          }
        }
      }
    }
  }
  std::printf("commands just after a start: %d accepted, %d refused\n", accepted, refused);
  TEST_ASSERT_TRUE(accepted > 0);
}

// Nothing was trusted at the start, so nothing that load() found is in doubt: decision 3, as in the middle of a night.
void test_a_position_set_with_a_broken_eeprom() {
  FakeEeprom e;
  Rig r(e);
  r.fitted();
  e.silent = true;
  ASK(r, ":74,1,70#", "OK#");
  r.run(500);
  TEST_ASSERT_TRUE(r.trusted());
}

// The supply of the drivers dips in a move, too short for two reads of the eFuse, while 12 V at the input stays up. The
// driver misses steps, which only MSCNT shows, unless they are a multiple of four full steps (PROTOCOL, "What the box cannot
// see").
void test_a_dip_of_the_motor_supply() {
  for (const int speed : {1000, 4000, 20000}) {
    int dips = 0, lost = 0, wrong = 0, most = 0;
    for (int ms = 1; ms <= 9; ms += 2) {
      for (int at = 0; at < 330; at += 7) {
        FakeEeprom e;
        Rig r(e);
        prepare(r);
        r.ask(":52,mot.1.speed," + std::to_string(speed) + "#:52,mot.1.accel,200000#");
        const int distance = speed * 3 / 10;
        const std::int64_t zero = r.motors.driver[0].shaft - std::int64_t{5000 - distance / 2} * 16;
        ASK(r, ":74" + ::at(1, 5000 - distance / 2), "OK#");
        ASK(r, ":71" + ::at(1, 5000 + distance / 2), "OK#");
        r.first_step();
        r.run(at);
        r.motors.shorted = true;
        r.run(ms);
        r.motors.shorted = false;
        r.run(1500);
        ++dips;
        const std::int64_t off = zero + std::int64_t{r.position()} * 16 - r.motors.driver[0].shaft;
        if (off == 0) continue;
        ++lost;
        if (!r.trusted()) continue;
        ++wrong;
        most = std::max(most, static_cast<int>(std::abs(off / 16)));
        TEST_ASSERT_EQUAL_INT64(0, off % 1024);
      }
    }
    std::printf("%d steps/s: %d dips, %d cost steps, %d of these unseen, at most %d steps\n", speed, dips, lost, wrong, most);
  }
}

// ---- anything in any order

// Where the motor is, compared with every position that would be trusted after a power cut: in every millisecond, and at
// every byte of every write to the EEPROM.
void test_random_sequences() {
  int cuts = 0, trusted = 0, starts = 0, moves = 0, syncs = 0;
  for (std::uint32_t round = 0; round < 40; ++round) {
    Random pick{round * 7919 + 1}, noise{round};
    FakeEeprom e;
    e.busy_polls = 1;
    auto r = std::make_unique<Rig>(e);
    struct Truth {
      std::int64_t zero = 0, size = 16;
      std::uint32_t axis = 0;
      bool set = false;
    } truth[2], before[2];  // `before` a `:74` that is not stored yet
    Settings now;  // of the box: what the test has set
    bool syncing = false;
    const auto usteps = [](int c) { return c == 1 ? Key::mot_1_usteps : Key::mot_2_usteps; };
    const auto check = [&](const FakeEeprom& memory) {
      for (int c = 1; c <= 2; ++c) {
        ++cuts;
        const Place p = found(memory, c);
        if (!p.trusted) continue;
        ++trusted;
        const Truth& t = truth[c - 1];
        const std::int64_t shaft = r->motors.driver[c - 1].shaft;
        const Truth& b = before[c - 1];
        if (b.set && b.zero + p.position * b.size == shaft) continue;
        TEST_ASSERT_TRUE(t.set);
        TEST_ASSERT_EQUAL_INT64(t.zero + p.position * t.size, shaft);
      }
    };
    const auto sync = [&](int c, std::int32_t position) {
      syncing = true;  // until `truth` is known
      const std::string answer = r->ask(":74" + at(c, position));
      syncing = false;
      if (answer != "OK#") return;
      truth[c - 1] = {0, 256 / now.value(usteps(c)), axis_crc(now, c), true};
      truth[c - 1].zero = r->motors.driver[c - 1].shaft - position * truth[c - 1].size;
      for (int ms = 0; ms < 40; ++ms) check(e), r->run(1);
      before[c - 1] = truth[c - 1];
      check(e);
    };
    const auto watch = [&](std::uint16_t address, const std::uint8_t* data, std::uint16_t size) {
      if (syncing) return;
      const std::vector<std::uint8_t> all(data, data + size);
      FakeEeprom torn;
      for (int bytes = 0; bytes <= size; bytes += address < kRing ? 9 : 5) {
        torn.memory = e.memory;
        cut(torn.memory, address, all, bytes, kRests[pick(3)], noise);
        check(torn);
      }
    };
    const auto set = [&](int c, const std::string& name, Key key, std::int32_t value) {
      if (r->ask(":52,mot." + std::to_string(c) + "." + name + "," + std::to_string(value) + "#") == "OK#") now.set_value(key, value);
    };
    e.before_write = watch;
    for (const int c : {1, 2}) set(c, "fitted", c == 1 ? Key::mot_1_fitted : Key::mot_2_fitted, 1);
    fast(*r);
    r->run(1900);
    Settings saved = now;
    r->ask(":23#");
    for (const int c : {1, 2}) sync(c, 5000);
    for (int i = 0; i < 50; ++i) {
      const int c = 1 + static_cast<int>(pick(2));
      switch (pick(13)) {
        case 0: case 1: case 2: case 3: moves += r->ask(":71" + at(c, static_cast<int>(pick(400)) + 4800)) == "OK#"; break;
        case 4: moves += r->ask(":72" + at(c, static_cast<int>(pick(300)) - 150)) == "OK#"; break;
        case 5: r->ask(":30#"); break;
        case 6:
          r->ask(":23#");
          saved = now;
          break;
        case 7: {
          r->power(false);
          r->run(1 + pick(3));
          r->power(true);
          break;
        }
        case 8:
          // With the coils off, the motor can jump to where its driver has it when they come on: so first a move (PROTOCOL).
          r->finish();
          r->run(1000);
          r->ask(":72" + at(c, r->position(c) > 100 ? -5 : 5));
          r->finish();
          r->run(600);
          if (((r->motors.driver[c - 1].shaft - r->motors.driver[c - 1].position) & 1023) != 0) break;
          ++syncs;
          sync(c, static_cast<int>(pick(9000)));
          break;
        case 9: set(c, "usteps", usteps(c), 8 << pick(3)); break;
        case 10: e.fail_writes = static_cast<int>(pick(4)); break;
        default: {  // the power is cut now, or the box restarts
          ++starts;
          r = started_again(e, *r);
          now = saved;
          r->run(1800);
          for (const int k : {1, 2}) {
            if (r->trusted(k)) check(e);
          }
          break;
        }
      }
      for (int ms = static_cast<int>(pick(500)); ms > 0; ms -= 7) {
        check(e);
        r->run(7);
      }
      e.fail_writes = 0;
      r->ask(":25#");
    }
    TEST_ASSERT_EQUAL_UINT32(0, r->steps.without_current);
  }
  std::printf("%d moves, %d syncs, %d starts, %d looks at what a power cut would leave, %d of them trusted\n", moves, syncs, starts, cuts, trusted);
  TEST_ASSERT_TRUE(moves > 300 && trusted > 10000 && cuts - trusted > 10000);
}

int main() {
  UNITY_BEGIN();
  RUN_TEST(test_a_new_eeprom);
  RUN_TEST(test_it_survives_a_restart);
  RUN_TEST(test_the_ring_goes_round_and_wears_all_pages_alike);
  RUN_TEST(test_a_cut_at_every_byte);
  RUN_TEST(test_a_write_that_fails);
  RUN_TEST(test_an_eeprom_that_stays_broken);
  RUN_TEST(test_an_old_record_behind_a_refused_one);
  RUN_TEST(test_what_other_firmware_left);
  RUN_TEST(test_a_newer_format);
  RUN_TEST(test_a_ring_that_cannot_be_read);
  RUN_TEST(test_only_with_the_axis_settings_it_was_set_with);
  RUN_TEST(test_a_cut_at_every_moment_of_a_move);
  RUN_TEST(test_a_cut_before_the_first_step);
  RUN_TEST(test_at_rest_it_is_trusted_after_a_cut);
  RUN_TEST(test_a_cut_move_needs_a_sync);
  RUN_TEST(test_a_loss_of_12_v_with_usb);
  RUN_TEST(test_no_step_before_the_note);
  RUN_TEST(test_an_eeprom_that_takes_no_note);
  RUN_TEST(test_the_first_step_is_not_late);
  RUN_TEST(test_a_restart_waits_for_the_store);
  RUN_TEST(test_how_long_until_it_is_stored);
  RUN_TEST(test_what_happens_just_after_a_move);
  RUN_TEST(test_safe_mode_touches_nothing);
  RUN_TEST(test_settings_and_the_stored_position);
  RUN_TEST(test_a_cut_while_a_profile_is_stored);
  RUN_TEST(test_the_counter_of_the_driver);
  RUN_TEST(test_a_correction_that_was_not_stored);
  RUN_TEST(test_the_first_record_of_a_start);
  RUN_TEST(test_a_record_that_is_only_just_readable);
  RUN_TEST(test_a_restart_with_a_broken_eeprom);
  RUN_TEST(test_the_tries_after_a_failed_sync);
  RUN_TEST(test_the_last_milliseconds_of_the_box);
  RUN_TEST(test_the_whole_box_with_a_ring_that_cannot_be_read);
  RUN_TEST(test_a_jump_that_nobody_has_seen_yet);
  RUN_TEST(test_the_gap_after_a_jump);
  RUN_TEST(test_a_silence_without_a_jump);
  RUN_TEST(test_a_position_set_before_the_driver_was_read);
  RUN_TEST(test_a_start_with_an_eeprom_that_takes_nothing);
  RUN_TEST(test_a_position_set_with_a_broken_eeprom);
  RUN_TEST(test_a_lost_trust_that_was_not_stored);
  RUN_TEST(test_a_dip_of_the_motor_supply);
  RUN_TEST(test_random_sequences);
  return UNITY_END();
}

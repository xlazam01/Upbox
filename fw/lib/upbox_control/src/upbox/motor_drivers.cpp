// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/motor_drivers.h"

namespace upbox {

namespace {

struct Keys {
  Key fitted, run_ma, hold_ma, mode, usteps, idle_off;
};
constexpr Keys kKeys[MotorDrivers::kCount] = {
    {Key::mot_1_fitted, Key::mot_1_run_ma, Key::mot_1_hold_ma, Key::mot_1_mode, Key::mot_1_usteps, Key::mot_1_idle_off},
    {Key::mot_2_fitted, Key::mot_2_run_ma, Key::mot_2_hold_ma, Key::mot_2_mode, Key::mot_2_usteps, Key::mot_2_idle_off}};

// Datasheet p. 21 to 33.
constexpr std::uint32_t kGconfUart = 1U << 6 | 1U << 7 | 1U << 8;  // pdn_disable, mstep_reg_select, multistep_filt
constexpr std::uint32_t kGconfVref = 1U << 0;  // I_scale_analog, also after a reset: no current, as VREF is at ground
constexpr std::uint32_t kGconfSpread = 1U << 2;
constexpr std::uint32_t kSendDelay = 2U << 8;  // 24 bits, as two drivers share the wire
// intpol, vsense = 1, TBL = 24 clocks, HEND 0, HSTRT 5. With 32 clocks StealthChop would need twice the coil voltage.
constexpr std::uint32_t kChopper = 1U << 28 | 1U << 17 | 1U << 15 | 5U << 4;
constexpr std::uint32_t kToff = 3, kToffMask = 0xF;
// The reset value, but at 23.4 kHz (pwm_freq 0) for the same reason: autoscale and autograd on, PWM_OFS 36.
constexpr std::uint32_t kStealth = 0xC10C0024;
// After a move the coils carry the run current for 2^20 + 4 * 2^18 clocks, 0.17 s, and then one step less every 2^18
// clocks, 22 ms: from the highest run current to IHOLD 0 in 0.68 s.
constexpr std::uint32_t kPowerDown = 4, kHoldDelay = 1;

constexpr std::uint32_t kLongestIdleMs = 3600000;  // the highest `idle_off`

constexpr std::uint32_t microsteps(std::int32_t per_step) {  // MRES: 256 is 0, a full step 8
  std::uint32_t mres = 8;
  for (; per_step > 1; per_step /= 2) --mres;
  return mres << 24;
}

constexpr std::int32_t temperature(std::uint32_t status) {
  constexpr std::int32_t kLimits[] = {157, 150, 143, 120};
  for (int i = 0; i < 4; ++i) {
    if ((status >> (11 - i) & 1) != 0) return kLimits[i];
  }
  return 0;
}

}  // namespace

bool MotorDrivers::connected(int index) const { return !safe_ && settings_.value(kKeys[index].fitted) != 0; }

// 12 V was measured so long after the event that a loss which caused it would show.
bool MotorDrivers::powered_after(std::uint32_t event_ms) const {
  InputSample sample;
  return input_.input(sample) && static_cast<std::int32_t>(sample.at_ms - event_ms - kConfirmMs) >= 0;
}

bool MotorDrivers::supply_fine_after(std::uint32_t event_ms) const {
  return quiet_reads_ == kQuietReads && static_cast<std::int32_t>(quiet_ms_[0] - event_ms) >= 0;
}

bool MotorDrivers::stealth(int index) const {
  return settings_.value(kKeys[index].mode) == 0 && settings_.value(kKeys[index].run_ma) >= tmc::kLeastStealthMa;
}

bool MotorDrivers::energized(int index) const {
  const Channel& c = channels_[index];
  if (!connected(index) || c.fault || c.trouble) return false;
#ifdef UPBOX_COIL
  if (c.coils == Coils::kRun) return true;
#endif
  return c.coils == Coils::kMove ||
         (c.coils == Coils::kRest && tmc::hold_step(settings_.value(kKeys[index].hold_ma)) >= 0);
}

MotorDrivers::Registers MotorDrivers::registers(int index) const {
  const Channel& c = channels_[index];
  const Keys& keys = kKeys[index];
  const int run = tmc::run_step(settings_.value(keys.run_ma));
  int hold = tmc::hold_step(settings_.value(keys.hold_ma));
  // Without tuning it rests at the run current until it has it.
  if (energized(index) && (c.coils == Coils::kMove || (stealth(index) && !c.tuned))) hold = run;
#ifdef UPBOX_COIL
  if (c.coils == Coils::kRun) hold = run;
#endif
  if (hold < 0) hold = 0;
  if (hold > run) hold = run;
  const bool on = energized(index) && c.known && !c.back;  // first everything else
  // Without current this bit stays as the driver has it, so that no write lets current in when none is wanted, and as few as
  // possible when it is. Any other change of GCONF then sets the bit.
  const std::uint32_t mode = kGconfUart | (stealth(index) ? 0 : kGconfSpread);
  const bool vref = !on && !(c.gconf_known && c.gconf == mode);
  const std::uint32_t chopper = kChopper | microsteps(c.back ? 256 : settings_.value(keys.usteps)) | (on ? kToff : 0);
  return {{chopper, kSendDelay,
           kHoldDelay << 16 | static_cast<std::uint32_t>(run) << 8 | static_cast<std::uint32_t>(hold), kPowerDown, 0, 0, 0,
           0, kStealth, mode | (vref ? kGconfVref : 0), chopper}};
}

bool MotorDrivers::outdated(int index) const {
  const Channel& c = channels_[index];
  if (!c.known || c.clear_flags) return true;
  const Registers r = registers(index);
  for (int i = 0; i < kRegisters; ++i) {
    if (r.value[i] != c.written.value[i]) return true;
  }
  return false;
}

// At once, also before the next tick.
void MotorDrivers::coils_off() {
  allowed_ = false;
  enable(false);
}

void MotorDrivers::regulate(std::uint32_t now_ms, bool powered) {
  if (!begun_) off_ms_ = regulated_ms_ = now_ms;  // the reset of the box switched the supply off
  begun_ = true;
  if (lost_) {
    coils_off();
    lost_ = false;
    powered = false;
  }
  if (powered_ && !powered) lose(now_ms);
  if (powered && !powered_) since_ms_ = now_ms;
  powered_ = powered;
  if (on_ && powered_ && !doubt_ && now_ms - since_ms_ >= kSoonMs) losses_ = 0;  // the end of the row

  if (purge_ && !on_ && !unknown_ && transfer_ == Transfer::kNone) {  // it was off already, without 12 V
    off_ms_ = now_ms;
    forget();
  }
  judge(now_ms);
#ifdef UPBOX_COIL
  for (Channel& c : channels_) {
    if (c.coils != Coils::kRun) c.run_ms = now_ms;
    if (now_ms - c.run_ms >= kRunMs) c.coils = Coils::kRest;
  }
#endif
  for (Channel& c : channels_) {
    const std::uint32_t passed = now_ms - regulated_ms_, left = kLongestIdleMs - c.rested_ms;
    c.rested_ms = c.coils != Coils::kRest ? 0 : c.rested_ms + (passed < left ? passed : left);
  }
  regulated_ms_ = now_ms;
  settle();
  talk(now_ms);
  for (int i = 0; i < kCount; ++i) tune(now_ms, i);
  if (may_enable(now_ms)) {
    allowed_ = true;  // the next tick does it
  } else {
    coils_off();
  }
}

// Coils at rest that the settings switch off are off for good, so that no setting switches them on (MartinLaza, #348).
void MotorDrivers::settle() {
  for (int i = 0; i < kCount; ++i) {
    const std::int32_t idle_s = settings_.value(kKeys[i].idle_off);  // at most 3.6e6 ms
    const bool holds = tmc::hold_step(settings_.value(kKeys[i].hold_ma)) >= 0 &&
                       (idle_s == 0 || channels_[i].rested_ms < static_cast<std::uint32_t>(idle_s) * 1000);
    const Coils coils = channels_[i].coils;
    if (coils != Coils::kOff && (!connected(i) || (coils == Coils::kRest && !holds))) stop(i + 1);
  }
}

// 12 V went away: no verdict on what was silent or signalled, and no fault, unless it was the third time.
void MotorDrivers::lose(std::uint32_t now_ms) {
  if (on_ || doubt_) {
    losses_ = (doubt_ ? doubt_ms_ : now_ms) - since_ms_ < kSoonMs ? losses_ + 1 : 0;
    if (losses_ >= kLosses) supply_fault_ = true;
  }
  break_off();
  for (Channel& c : channels_) {
    ++c.mishaps;
    if (doubt_ && !c.fault) c.silent = false;  // perhaps it was the supply
    c.checked = c.trouble = c.tuned = c.tuning = false;
    c.pushed = c.doubted = c.unsure = false;
    c.failures = 0;
    if (supply_fault_) c.coils = Coils::kOff;
  }
  doubt_ = false;
  check_ = Check::kNone;
  faults_seen_ = quiet_reads_ = 0;
}

// The look at a driver. As in failed(): a register that was being written can have its old or its new value.
void MotorDrivers::break_off() {
  if (step_ >= Step::kClear) channels_[visited_].known = false;
  step_ = Step::kNone;
}

// It does not answer, and its bridges may be on. ENN alone switches them off, and that of both drivers.
bool MotorDrivers::stuck(int index) const { return channels_[index].silent && channels_[index].maybe_live; }

// The supply went off, and not because 12 V did. It stays off until the drivers have forgotten everything.
// `retry`: the I/O expander did not answer, so it is switched again. A move that has not started waits for that.
void MotorDrivers::forget(bool retry) {
  step_ = Step::kNone;
  for (Channel& c : channels_) {
    ++c.mishaps;  // a fault or a reset that was not read yet: nobody can tell any more
    // After a clear they are off since the fault, or a command came since.
    if (!purge_ && !(retry && c.coils == Coils::kMove)) c.coils = Coils::kOff;
    c.known = c.configured = c.checked = c.live = c.maybe_live = c.trouble = c.tuned = c.tuning = false;
    c.arming = c.gconf_known = false;
    c.pushed = c.doubted = c.unsure = false;
    c.failures = 0;
#ifdef UPBOX_COIL
    c.first_gstat = -1;
#endif
    if (!c.fault) c.silent = false;  // it was the supply, or nobody needs the driver any more
  }
  purge_ = false;
}

void MotorDrivers::judge(std::uint32_t now_ms) {
  if (doubt_ && powered_after(doubt_ms_)) {
    doubt_ = false;
    supply_fault_ = true;
    fed_back_ = check_ == Check::kAlive;
    check_ = Check::kNone;
    off_ms_ = now_ms;
    forget();
  }
  for (int i = 0; i < kCount; ++i) {
    Channel& c = channels_[i];
    if (!connected(i)) {
      c.coils = Coils::kOff;
      c.trouble = false;
    }
    if (c.fault || doubt_) continue;
    if (!connected(i) && !c.maybe_live) {
      c.silent = false;
      continue;
    }
    // Its coils go off at once. Whose fault it is shows later: a short of the supply silences the drivers too, and the
    // reads of the eFuse wait while a save keeps the I2C bus.
    if (!c.silent && c.failures >= kTries && powered_after(c.failed_ms)) {
      c.silent = true;
      ++c.mishaps;
      c.coils = Coils::kOff;
      c.live = c.tuned = c.tuning = false;
      if (stuck(i)) {
        for (Channel& both : channels_) both.coils = Coils::kOff, ++both.mishaps;
      }
    }
    if (!c.silent && !(c.trouble && powered_after(c.trouble_ms))) continue;
    if (!supply_fine_after(c.silent ? c.failed_ms : c.trouble_ms)) continue;
    c.fault = failure_ = true;
    c.coils = Coils::kOff;
    c.trouble = false;
    locked_ = locked_ || stuck(i);
  }
}

void MotorDrivers::tune(std::uint32_t now_ms, int index) {
  Channel& c = channels_[index];
  if (!c.live || !energized(index) || !stealth(index)) {
    c.tuned = c.tuning = false;
    return;
  }
  InputSample sample;
  const std::int32_t mv = input_.input(sample) ? input_mv(sample.bus) : 0;
  const int run = tmc::run_step(settings_.value(kKeys[index].run_ma));
  if (c.tuned && c.coils == Coils::kRest) {
    // The hold current rises with 12 V, because StealthChop does not regulate it. The products are at most 4.1e6.
    if (c.tuned_step != run || (c.tuned_mv != 0 && mv * 100 > c.tuned_mv * 105)) c.tuned = false;
  }
  if (c.tuned) return;
  if (!allowed_ || !c.checked || outdated(index)) {
    c.tuning = false;
  } else if (!c.tuning) {
    c.tuning = true;
    c.tuning_ms = now_ms;
  } else if (now_ms - c.tuning_ms >= kTuneMs) {
    c.tuning = false;
    c.tuned = true;
    c.tuned_step = run;
    c.tuned_mv = mv;
  }
}

bool MotorDrivers::may_enable(std::uint32_t now_ms) const {
  if (!on_ || !wanted(now_ms)) return false;
  bool live = false;
  for (int i = 0; i < kCount; ++i) {
    const Channel& c = channels_[i];
    // ENN is common: a driver that may be on and does not answer keeps the other one off too.
    if (c.maybe_live && (c.silent || !c.checked)) return false;
    if (c.arming && !allowed_) return false;
    live = live || (c.live && energized(i));
  }
  return live;
}

bool MotorDrivers::ready(int channel) const {
  const int i = channel - 1;
  const Channel& c = channels_[i];
  return allowed_ && c.live && energized(i) && (c.tuned || !stealth(i)) && !outdated(i) && c.place != Place::kNever;
}

bool MotorDrivers::rests_at_run(int channel) const {
  const int i = channel - 1;
  const Channel& c = channels_[i];
  if (!current(channel) || !energized(i)) return false;
#ifdef UPBOX_COIL
  if (c.coils == Coils::kRun) return true;
#endif
  return c.coils == Coils::kRest && stealth(i) && !c.tuned;
}

// ---- the bus

void MotorDrivers::go(std::uint32_t now_ms, Step step) {
  Channel& c = channels_[visited_];
  const auto driver = static_cast<std::uint8_t>(visited_);  // MS1 of channel 2 is high
  step_ = step;
  switch (step) {
    case Step::kNone: return;
    case Step::kGstat:
    case Step::kReset:
    case Step::kResetAfter: return bus_.read(now_ms, driver, tmc::kGstat);
    case Step::kStatus: return bus_.read(now_ms, driver, tmc::kDrvStatus);
    case Step::kPosition: return bus_.read(now_ms, driver, tmc::kMscnt);
    case Step::kCountBefore:
    case Step::kCountAfter: return bus_.read(now_ms, driver, tmc::kIfcnt);
    case Step::kClear: return bus_.write(now_ms, driver, tmc::kGstat, c.flags);  // one that came since stays
    case Step::kWrite:
      if (next_register_ == kMode) c.gconf_known = false;
      return bus_.write(now_ms, driver, kAddress[next_register_], c.writing.value[next_register_]);
    case Step::kGconf: return bus_.read(now_ms, driver, tmc::kGconf);
    case Step::kChopconf: return bus_.read(now_ms, driver, tmc::kChopconf);
  }
}

void MotorDrivers::talk(std::uint32_t now_ms) {
  const TmcBus::Result result = bus_.poll(now_ms);
  if (check_ == Check::kAsked) return ask(now_ms, result);
  if (step_ != Step::kNone) {
    if (result == TmcBus::Result::kFailed) {
      failed(now_ms);
    } else if (result == TmcBus::Result::kDone) {
      answered(now_ms);
    }
  }
  if (check_ == Check::kWaiting) return ask(now_ms, result);
  if (!bus_.ready(now_ms) || !on_ || !powered_ || doubt_ || now_ms - since_ms_ < kSettleMs) return;
  if (step_ != Step::kNone) return go(now_ms, step_);
  for (int n = 0; n < kCount; ++n) {
    const int i = (visited_ + 1 + n) % kCount;  // in turn
    const Channel& c = channels_[i];
    if (c.silent) continue;
    const bool due = static_cast<std::int32_t>(now_ms - c.due_ms) >= 0;
    const bool checked = c.checked && !c.cleared;
    if (checked && !due && (c.failures > 0 || !outdated(i))) continue;
    if (!checked && c.failures > 0 && !due) continue;
    visited_ = i;
    channels_[i].look_ms = now_ms;
    return go(now_ms, Step::kGstat);
  }
}

// Of the last steps: MSCNT is looked at only later than that.
bool MotorDrivers::moved_lately(std::uint32_t now_ms) const {
  const Channel& c = channels_[mover_];
  return c.turning || (c.place == Place::kUnknown && now_ms - c.stepped_ms <= kMovedMs);
}

// Once: whatever is not a good answer in time is a fault of the supply.
void MotorDrivers::ask(std::uint32_t now_ms, TmcBus::Result result) {
  if (check_ == Check::kAsked) {
    if (result == TmcBus::Result::kNone) return;
    const bool alive = result == TmcBus::Result::kDone && (bus_.value() & tmc::kGstatAll) == 0;
    check_ = alive ? Check::kAlive : Check::kNone;
  } else if (now_ms - check_ms_ > kAskUntilMs) {
    check_ = Check::kNone;
  } else if (now_ms - check_ms_ >= kAskFromMs && bus_.ready(now_ms)) {
    check_ = Check::kAsked;
    bus_.read(now_ms, static_cast<std::uint8_t>(mover_), tmc::kGstat);
  }
}

void MotorDrivers::report_trouble(std::uint32_t now_ms, Channel& c) {
  if (!c.checked || c.cleared || !c.known || c.trouble) return;
  c.trouble = true;
  c.trouble_ms = now_ms;
  ++c.mishaps;
}

// Sets the next step, which begins when the bus is ready.
void MotorDrivers::answered(std::uint32_t now_ms) {
  Channel& c = channels_[visited_];
  const std::uint32_t value = bus_.value();
  switch (step_) {
    case Step::kNone:
      return;
    case Step::kGstat:
      c.flags = value & tmc::kGstatAll;
#ifdef UPBOX_COIL
      if (c.first_gstat < 0) c.first_gstat = static_cast<int>(c.flags);
#endif
      if ((value & tmc::kGstatReset) != 0) {
        if (c.configured) {
          c.was_reset = true;
          ++c.mishaps;
          // A move that waits since 12 V came back was asked for after the reset.
          if (c.checked || c.coils != Coils::kMove) c.coils = Coils::kOff;
        }
        if (c.exposed) ++c.displaced;
        c.known = c.gconf_known = c.configured = c.live = c.tuned = c.tuning = false;
        c.maybe_live = c.arming;  // the reset can have come before that write
        c.pushed = c.doubted = c.unsure = false;
        c.back = c.place != Place::kNever;
      }
      c.exposed = false;
      // What it reports for the first time after 12 V came can be from the loss before.
      if ((value & (tmc::kGstatReset | tmc::kGstatDrvErr)) != 0 && (!c.checked || c.cleared || !c.known)) c.clear_flags = true;
      if ((value & tmc::kGstatDrvErr) != 0) report_trouble(now_ms, c);
      step_ = Step::kStatus;
      return;
    case Step::kStatus:
      c.status = value;
      if ((value & (tmc::kStatusShort | tmc::kStatusOvertemperature)) != 0) report_trouble(now_ms, c);
      step_ = Step::kPosition;
      return;
    case Step::kPosition:
      c.position = static_cast<std::uint16_t>(value & 0x3FF);
      if (c.turning || now_ms - c.stepped_ms < kStillMs) {
        // it is still on its way
      } else if (!c.back) {
        see_place(c);
      } else if (!outdated(visited_)) {
        set_back(c);
      }
      if (outdated(visited_)) {
        step_ = Step::kCountBefore;
        return;
      }
      break;
    case Step::kCountBefore:
      count_ = static_cast<std::uint8_t>(value);
      c.writing = registers(visited_);
      next_register_ = -1;
      if (c.clear_flags) {
        step_ = Step::kClear;
      } else {
        next_write();
      }
      return;
    case Step::kClear:
    case Step::kWrite:
      ++count_;
      if (step_ == Step::kWrite && next_register_ == kMode && c.arming) {
        step_ = Step::kResetAfter;
      } else {
        next_write();
      }
      return;
    case Step::kReset:
    case Step::kResetAfter:
      if ((value & tmc::kGstatReset) != 0) {  // everything again. The next look deals with it
        c.known = c.gconf_known = false;
        step_ = Step::kNone;
        return;
      }
      if (step_ == Step::kResetAfter) {
        c.exposed = false;
        next_write();
        return;
      }
      c.arming = c.maybe_live = true;
      c.exposed = allowed_;
      step_ = Step::kWrite;
      return;
    case Step::kCountAfter:
      if (static_cast<std::uint8_t>(value) != count_) return failed(now_ms);
      step_ = Step::kGconf;
      return;
    case Step::kGconf:
      c.gconf = value;
      c.gconf_known = value == c.writing.value[kMode];
      if (!c.gconf_known) return failed(now_ms);
      step_ = Step::kChopconf;
      return;
    case Step::kChopconf:
      if (value != c.writing.value[kLast]) return failed(now_ms);
      c.written = c.writing;
      c.known = c.configured = true;
      c.clear_flags = false;
      c.live = c.maybe_live = (value & kToffMask) != 0;
      c.arming = false;
      break;
  }
  step_ = Step::kNone;
  c.checked = true;
  c.cleared = false;
  c.looked_ms = c.look_ms;
  c.failures = 0;
  c.due_ms = now_ms + next_look(now_ms, c);
}

std::uint32_t MotorDrivers::next_look(std::uint32_t now_ms, const Channel& c) const {
  if (c.turning || (!c.back && !c.unsure && c.place == Place::kKnown)) return kReadMs;
  const std::uint32_t since = now_ms - c.stepped_ms;
  return since < kStillMs ? kStillMs - since : kAgainMs;
}

// A reset between GSTAT and MSCNT of one look puts MSCNT to 0 unseen. So a new place counts once the next look finds it too,
// and its GSTAT no reset. One that nobody has sent steps for was not made by the box.
void MotorDrivers::see_place(Channel& c) {
  const bool same = c.place == Place::kKnown && c.where == c.position;
  if (same) c.accept = false;
  if (!same && c.unsure && c.seen == c.position) {
    const int off = ((c.position - c.expected + 512) & 1023) - 512;
    const bool right = c.place == Place::kUnknown ? !c.counted || (off < c.step && -off < c.step) : c.place == Place::kNever;
    if (!right && !c.accept) ++c.displaced;
    c.counted = c.accept = false;
    c.place = Place::kKnown;
    c.where = c.position;
    c.unsure = false;
    return;
  }
  c.unsure = !same;
  c.seen = c.position;
}

// After a reset, with the bridges off: the shorter way round the 1024 counts, then MSCNT has to be right. At 256 microsteps
// every count can be reached, whatever `usteps` was and is, and the driver has no steps to fill in.
void MotorDrivers::set_back(Channel& c) {
  if (c.place == Place::kUnknown) {
    c.back = false;
    ++c.displaced;
    return;
  }
  const int ahead = (c.where - c.position) & 1023, pulses = ahead > 512 ? ahead - 1024 : ahead;
  if (pulses != 0 && !c.pushed) {
    c.pushed = steps_.set_back(visited_ + 1, pulses);
    return;
  }
  if (pulses != 0 && !c.doubted) {  // perhaps a reset, which the next look finds
    c.doubted = true;
    return;
  }
  if (pulses != 0) ++c.displaced;
  c.back = false;
  c.where = c.position;
}

void MotorDrivers::next_write() {
  Channel& c = channels_[visited_];
  const bool on = (c.writing.value[kLast] & kToffMask) != 0;
  while (++next_register_ < kRegisters) {
    if (next_register_ == (on ? 0 : kLast)) continue;
    if (c.known && c.writing.value[next_register_] == c.written.value[next_register_]) continue;
    if (next_register_ == kMode && c.gconf_known && c.writing.value[kMode] == c.gconf) continue;
    if (on && next_register_ == kLast) c.maybe_live = true;
    step_ = next_register_ == kMode && (c.writing.value[kMode] & kGconfVref) == 0 ? Step::kReset : Step::kWrite;
    return;
  }
  step_ = Step::kCountAfter;
}

void MotorDrivers::failed(std::uint32_t now_ms) {
  Channel& c = channels_[visited_];
  // Something was sent, and what the driver took of it is not known: everything again, first the bridges off.
  if (step_ >= Step::kClear) c.known = false;
  step_ = Step::kNone;
  ++c.failures;
  if (c.failures == kTries) c.failed_ms = now_ms;
  c.due_ms = now_ms + (connected(visited_) ? kAgainMs : kReadMs);
}

// ---- the supply

bool MotorDrivers::wanted(std::uint32_t now_ms) const {
  return (connected(0) || connected(1)) && powered_ && !supply_fault_ && !doubt_ && !purge_ && (on_ || now_ms - off_ms_ >= kOffMs);
}

bool MotorDrivers::poll(std::uint32_t now_ms, bool may_start) {
  if (transfer_ != Transfer::kNone) {
    if (supply_.state() == MotorSupplyPort::State::kBusy) return true;
    finish(now_ms);
  }
  if (!may_start) return false;
  const bool to = wanted(now_ms);
  if (unknown_ ? now_ms - switched_ms_ >= kRetryMs : to != on_) {
    if (!to) coils_off();
    for_good_ = (powered_ && !doubt_) || supply_fault_ || purge_;  // now: 12 V can be back before the transfer ends
    transfer_ = to ? Transfer::kOn : Transfer::kOff;
    supply_.switch_on(to);
    return true;
  }
  if (!on_) {
    faults_seen_ = 0;
    fault_read_ms_ = now_ms;
    return false;
  }
  if (now_ms - fault_read_ms_ < (faults_seen_ == 0 ? kFaultReadMs : kFaultAgainMs)) return false;
  fault_read_ms_ = now_ms;
  transfer_ = Transfer::kFault;
  supply_.read_fault();
  return true;
}

void MotorDrivers::finish(std::uint32_t now_ms) {
  const Transfer what = transfer_;
  const bool done = supply_.state() == MotorSupplyPort::State::kDone;
  transfer_ = Transfer::kNone;
  if (what != Transfer::kFault) {
    const bool retry = unknown_ || !done;
    unknown_ = !done;
    switched_ms_ = now_ms;
    on_ = what == Transfer::kOn && done;
    quiet_reads_ = 0;
    if (check_ == Check::kSwitching) {
      check_ = done && now_ms - doubt_ms_ <= kPromptMs ? Check::kWaiting : Check::kNone;
      check_ms_ = now_ms;
    }
    if (on_) {
      since_ms_ = now_ms;
    } else if (for_good_) {
      off_ms_ = now_ms;
      forget(retry);
    }
    return;
  }
  // A read that failed tells nothing, but a silent driver is reported also without the I/O expander.
  if (done && supply_.fault()) {
    quiet_reads_ = 0;
  } else {
    quiet_ms_[0] = quiet_ms_[1];
    quiet_ms_[1] = fault_read_ms_;
    if (quiet_reads_ < kQuietReads) ++quiet_reads_;
  }
  if (!done) return;
  faults_seen_ = supply_.fault() ? faults_seen_ + 1 : 0;
  if (faults_seen_ < kFaultReads) return;
  faults_seen_ = 0;
  coils_off();  // the pin is faster than the I/O expander, which switches the supply off next
  doubt_ = true;
  doubt_ms_ = now_ms;
  check_ = moved_lately(now_ms) ? Check::kSwitching : Check::kNone;
  for (Channel& c : channels_) ++c.mishaps;
}

// ---- for the commands

protocol::Error MotorDrivers::check(int channel) const {
  if (channel < 1 || channel > kCount) return protocol::Error::kBadParameter;
  if (!connected(channel - 1) || !powered_) return protocol::Error::kNotAvailable;
  if (channels_[channel - 1].fault || supply_fault_ || locked_ || stuck(0) || stuck(1)) return protocol::Error::kLatchedFault;
  return protocol::Error::kNone;
}

protocol::Error MotorDrivers::drive(int channel, Coils coils) {
  if (channel < 1 || channel > kCount) return protocol::Error::kBadParameter;
  if (coils == Coils::kOff) {
    stop(channel);
    return protocol::Error::kNone;
  }
  const protocol::Error error = check(channel);
  if (error == protocol::Error::kNone) channels_[channel - 1].coils = coils;
  return error;
}

void MotorDrivers::end_move(int channel, Coils to) {
  Channel& c = channels_[channel - 1];
  if (c.coils != Coils::kMove) return;
  if (to == Coils::kOff) return stop(channel);
  c.coils = to;
  c.rested_ms = 0;  // here too: regulate() does not see a move that ends in the packet that began it
}

void MotorDrivers::turned(int channel, std::uint32_t now_ms, bool stepped, bool complete, std::int32_t net) {
  Channel& c = channels_[channel - 1];
  c.turning = false;
  if (!stepped) return;
  if (c.place == Place::kKnown) c.expected = c.where;
  c.counted = complete && (c.place == Place::kKnown || c.counted);
  c.accept = false;
  c.step = static_cast<std::uint16_t>(256 / settings_.value(kKeys[channel - 1].usteps));
  c.expected = static_cast<std::uint16_t>((c.expected + static_cast<std::uint32_t>(net) * c.step) & 1023);  // modulo 2^32
  c.place = Place::kUnknown;
  c.unsure = false;
  c.stepped_ms = now_ms;
  c.due_ms = now_ms + kStillMs;
}

void MotorDrivers::restore(int channel, std::uint16_t mscnt) {
  channels_[channel - 1].place = Place::kKnown;
  channels_[channel - 1].where = mscnt;
}

bool MotorDrivers::place(int channel, std::uint16_t& mscnt) const {
  const Channel& c = channels_[channel - 1];
  if (c.place == Place::kKnown) mscnt = c.where;
  return c.place == Place::kKnown;
}

bool MotorDrivers::placing(int channel) const {
  return place_unsure(channel) && on_ && powered_ && !doubt_ && !channels_[channel - 1].silent;
}

void MotorDrivers::accept_place(int channel) {
  channels_[channel - 1].counted = false;
  channels_[channel - 1].accept = true;
}

#ifdef UPBOX_COIL
protocol::Error MotorDrivers::bench_pulses(int channel, int pulses) {
  if (pulses < -511 || pulses > 511) return protocol::Error::kBadParameter;
  Channel& c = channels_[channel - 1];
  if (!c.known || c.place != Place::kKnown || !powered_) return protocol::Error::kNotAvailable;
  if (energized(channel - 1) || c.maybe_live || c.back) return protocol::Error::kBusy;
  c.where = static_cast<std::uint16_t>((c.where + pulses) & 1023);
  c.back = true;
  c.pushed = c.doubted = c.unsure = false;
  return protocol::Error::kNone;
}
#endif

bool MotorDrivers::fine_until(int channel, std::uint32_t ms) const {
  const Channel& c = channels_[channel - 1];
  return c.checked && c.place == Place::kKnown && static_cast<std::int32_t>(c.looked_ms - ms) >= 0 && powered_after(ms) &&
         supply_fine_after(ms);
}

// The other channel may hold its motor, so ENN goes high only if nothing else needs it. Else the driver is told to.
void MotorDrivers::stop(int channel) {
  channels_[channel - 1].coils = Coils::kOff;
  if (!energized(0) && !energized(1)) coils_off();
}

MotorDrivers::Reading MotorDrivers::read(int channel) const {
  const Channel& c = channels_[channel - 1];
  if (!connected(channel - 1)) return {};
  if (!on_ || !powered_ || !c.checked || c.cleared || c.silent || c.failures >= kTries) return {false, 0, false, 0, c.was_reset};
  return {true, temperature(c.status), (c.status & tmc::kStatusPrewarning) != 0, c.position, c.was_reset};
}

bool MotorDrivers::take_failure() {
  const bool failure = failure_;
  failure_ = false;
  return failure;
}

void MotorDrivers::clear() {
  supply_fault_ = fed_back_ = locked_ = false;
  losses_ = 0;
  purge_ = purge_ || stuck(0) || stuck(1);
  if (channels_[visited_].fault || channels_[visited_].silent) break_off();  // it has read the old report already
  for (Channel& c : channels_) {
    if (c.fault || c.silent) {  // its old report does not count
      c.cleared = true;
      c.trouble = false;
    }
    if (c.silent) c.failures = 0;
    c.fault = c.silent = c.was_reset = false;
  }
}

}  // namespace upbox

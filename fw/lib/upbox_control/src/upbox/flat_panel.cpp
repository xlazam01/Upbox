// SPDX-License-Identifier: GPL-3.0-or-later
#include "upbox/flat_panel.h"

namespace upbox {

// 12 V was measured so long after the event that a loss which caused it would show.
bool FlatPanel::powered_after(std::uint32_t event_ms) const {
  InputSample sample;
  return input_.input(sample) && static_cast<std::int32_t>(sample.at_ms - event_ms - kConfirmMs) >= 0;
}

void FlatPanel::regulate(std::uint32_t now_ms, bool powered) {
  if (!powered || !on_) off_ms_ = now_ms;
  if (new_) asked_ms_ = now_ms;
  new_ = false;
  if (!powered) {  // no verdict on what was silent or signalled, and no fault
    if (doubt_) light_.block(false);
    doubt_ = false;
    faults_seen_ = 0;
    if (!silent_) bus_.retry();
    return stop();
  }
  if (doubt_ && powered_after(doubt_ms_)) {
    doubt_ = false;
    supply_fault_ = true;
  }

  if (bus_.poll(now_ms) == ServoBus::Result::kAnswered) {
    known_ = true;
    status_ = bus_.status();
    if (status_ != 0) error_ = true;
    // The answer to the last packet of a test that was stopped can come during the next one, before its first packet.
    if (running() && answered_ < sent_ && ++answered_ == wanted_) test_ = Test::kDone;
  }
  if (bus_.stopped() && !silent_ && powered_after(bus_.sent_ms())) {
    silent_ = true;
    if (running()) test_ = Test::kSilent;
  }
  if (!running()) return;
  if (settings_.value(Key::fp_fitted) == 0 || light_.grounded()) return stop();
  if (now_ms - (on_ ? off_ms_ : asked_ms_) >= kMostMs) return stop();
  if (now_ms - off_ms_ < kStartMs) return;
  if (bus_.ping(now_ms, static_cast<std::uint8_t>(settings_.value(Key::fp_servo_id)))) ++sent_;
}

bool FlatPanel::poll(std::uint32_t now_ms, bool may_start) {
  if (transfer_ != Transfer::kNone) {
    if (supply_.state() == PanelSupplyPort::State::kBusy) return true;
    finish(now_ms);
  }
  if (!may_start) return false;
  if (unknown_ ? now_ms - since_ms_ >= kRetryMs : wanted() != on_) {
    transfer_ = wanted() ? Transfer::kOn : Transfer::kOff;
    supply_.switch_on(wanted());
    return true;
  }
  if (!on_ && !light_.supplied()) {
    faults_seen_ = 0;
    fault_read_ms_ = now_ms;
    return false;
  }
  if (doubt_ || now_ms - fault_read_ms_ < kFaultReadMs) return false;
  fault_read_ms_ = now_ms;
  transfer_ = Transfer::kFault;
  supply_.read_fault();
  return true;
}

void FlatPanel::finish(std::uint32_t now_ms) {
  const Transfer what = transfer_;
  const bool done = supply_.state() == PanelSupplyPort::State::kDone;
  transfer_ = Transfer::kNone;
  if (what != Transfer::kFault) {
    unknown_ = !done;
    on_ = what == Transfer::kOn && done;
    since_ms_ = now_ms;
    return;
  }
  if (!done) return;
  faults_seen_ = supply_.fault() ? faults_seen_ + 1 : 0;
  if (faults_seen_ < kFaultReads) return;
  faults_seen_ = 0;
  doubt_ = true;  // which switches the share of the servo off, and block() that of the light
  doubt_ms_ = now_ms;
  light_.block(true);
  stop();
}

protocol::Error FlatPanel::test(std::int32_t pings, bool powered) {
  if (pings < 1 || pings > kMostPings) return protocol::Error::kBadParameter;
  if (safe_ || !powered || settings_.value(Key::fp_fitted) == 0) return protocol::Error::kNotAvailable;
  if (running()) return protocol::Error::kBusy;
  if (supply_fault_ || doubt_ || servo_faulty() || light_.grounded()) return protocol::Error::kLatchedFault;
  test_ = Test::kRunning;
  new_ = true;
  wanted_ = pings;
  sent_ = answered_ = 0;
  return protocol::Error::kNone;
}

// Gives a silent servo three more packets, but only after a stop: else `:86#` in a loop would go around the limit.
void FlatPanel::clear() {
  if (supply_fault_) light_.block(false);
  if (silent_) bus_.retry();
  supply_fault_ = silent_ = error_ = false;
}

// A packet that is out still counts as unanswered if no answer comes.
void FlatPanel::stop() {
  if (running()) test_ = Test::kBroken;
}

}  // namespace upbox

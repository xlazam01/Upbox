# SPDX-License-Identifier: GPL-3.0-or-later
"""Issue #347, moves. Only with `--move <channel>` and the image g0b1_coil: the normal one has no `:78`.

A connected motor turns, at 300 mA. Read the currents back before you connect one (fw/tools/README.md).
Of the motor faults, a run clears only a motor feeding current back (bits 8 and 18) that a test of it ends with. Every
other one stays latched, so that no test switches the supply on into a short, and the later move tests fail at once.
The restart at the end of a run clears it, as every restart does (PROTOCOL). With `mot.n.fitted` 1 stored, this restart
switches the motor supply on once more.
"""
import random
import time

import pytest

SPEED, ACCEL = "speed", "accel"
CURRENTS = {"hold_ma": 240, "run_ma": 300}  # in this order: the box refuses a hold current above the run current
MICROSTEPS = {1: 256, 2: 128, 4: 64, 8: 32, 16: 16, 32: 8, 64: 4, 128: 2, 256: 1}  # MSCNT for each step
MOTOR_FAULTS = 1 << 8 | 1 << 14 | 1 << 15 | 1 << 18  # of `:33#`: those that `:76,1#` clears
FEEDBACK = 1 << 8 | 1 << 18  # and no other motor fault: the one that this module clears (#548)


def motor_faults(box):
    return int(box.do(":33#").split(",")[4], 16) & MOTOR_FAULTS


def in_words(faults):
    words = f"motor faults {faults:x}: bits {', '.join(str(bit) for bit in range(32) if faults >> bit & 1)}"
    if faults != FEEDBACK:
        words += ". They stay latched until the restart at the end of the run: check the wiring before you run the"
        words += " tests again or restart the box"
    return words


class Motor:
    def __init__(self, box, channel):
        self.box, self.channel = box, channel
        self.reported = False  # a test has failed with the motor faults

    def get(self, name):
        return self.box.do(f":51,mot.{self.channel}.{name}#")

    def set(self, name, value):
        self.box.do(f":52,mot.{self.channel}.{name},{value}#")

    def move(self, steps):
        command = f":78,{self.channel},{steps}#"
        answer = self.box.ask(command)
        if answer.startswith("ERR") and (faults := motor_faults(self.box)):
            self.reported = True
            pytest.fail(f"{command} answered {answer}: {in_words(faults)}", pytrace=False)
        assert not answer.startswith("ERR"), f"{command} answered {answer}"

    def halt(self):
        self.box.do(f":78,{self.channel},0#")

    def read(self):
        """state, position, target, trusted, why it ended, MSCNT, steps that came late"""
        _, *fields = self.box.do(f":78,{self.channel}#").split(",")
        return [int(f) if f else None for f in fields]

    def stand(self, timeout=60):
        """Until it stands and the driver was read again."""
        end = time.monotonic() + timeout
        while self.read()[0] != 1:
            assert time.monotonic() < end, "the motor does not stop"
            time.sleep(0.02)
        time.sleep(0.6)  # also the 0.25 s after which a motor fault shows
        return self.read()

    def finish(self, timeout=60):
        """`stand`, and the test fails if there is a motor fault."""
        reading = self.stand(timeout)
        if faults := motor_faults(self.box):
            self.reported = True
            pytest.fail(f"the move ended with {in_words(faults)}", pytrace=False)
        return reading


@pytest.fixture
def motor(box, pytestconfig):
    channel = pytestconfig.getoption("--move")
    if channel is None:
        pytest.skip("needs --move <channel>: a connected motor turns")
    if box.ask(f":78,{channel}#").startswith("ERR"):
        pytest.skip("needs the image g0b1_coil")
    m = Motor(box, channel)
    if faults := motor_faults(box):
        pytest.fail(f"before the test there are already {in_words(faults)}", pytrace=False)
    names = ("fitted", SPEED, ACCEL, "mode", "run_ma", "hold_ma")  # back in this order: the old run current may be lower
    before = {name: m.get(name) for name in names}
    try:
        for name, value in CURRENTS.items():
            if name == "run_ma" or int(before["run_ma"]) >= value:
                m.set(name, value)
        m.set("hold_ma", CURRENTS["hold_ma"])
        assert {name: int(m.get(name)) for name in CURRENTS} == CURRENTS
        m.set("fitted", 1)
        time.sleep(2.5)  # the supply stays off for 1 s first
        yield m
    finally:
        if m.read()[0] != 1:
            m.halt()
        m.stand()
        faults = motor_faults(box)
        if faults == FEEDBACK:
            box.do(":76,1#")
        m.set("hold_ma", 0)
        for name in names:
            m.set(name, before[name])
        if faults == FEEDBACK:
            time.sleep(2)  # PROTOCOL: a position set about 1.7 s after `:76,1#` stays trusted
        if faults and not m.reported:
            pytest.fail(f"the test left {in_words(faults)}", pytrace=False)


def test_100_moves_and_halts(motor):  # FW-30
    rng = random.Random(347)
    each = MICROSTEPS[int(motor.get("usteps"))] * (-1 if motor.get("reverse") == "1" else 1)
    motor.move(1)
    _, start, _, _, _, count, late = motor.finish()
    assert count is not None, "the driver does not answer"
    for i in range(100):
        motor.set(SPEED, 20000 if rng.random() < 0.5 else rng.randint(100, 20000))
        motor.set(ACCEL, rng.randint(5000, 50000))
        # Every other move goes back, so that the shaft ends where it began.
        at = motor.read()[1]
        steps = start - at if i % 2 else rng.choice((-1, 1)) * rng.randint(1, 4000)
        if steps == 0:
            continue
        motor.move(steps)
        halted = i % 4 == 0
        if halted:
            time.sleep(rng.random() * 0.5)
            motor.halt()
        state, position, target, _, end, mscnt, _ = motor.finish()
        assert (state, target) == (1, at + steps)
        assert end in (1, 2) if halted else (end, position) == (1, target)
        assert (mscnt - count - each * (position - start)) % 1024 == 0, f"move {i}: steps lost or added"
    late = motor.read()[6] - late
    print(f"100 moves, {late} steps late")
    motor.set(SPEED, 1000)
    if motor.read()[1] != start:
        motor.move(start - motor.read()[1])
        motor.finish()
    assert motor.read()[1] == start


def test_the_driver_counts_with_its_coils_off(motor):  # PROTOCOL, "After a driver reset at rest"
    usteps = motor.get("usteps")
    try:
        motor.set("usteps", 256)  # a coarser setting does not keep values of MSCNT between its steps
        motor.move(1)
        motor.finish()
        motor.set("hold_ma", 0)
        time.sleep(0.5)
        for pulses in (1, 16, 100, 511, -1, -16, -100, -511):
            before = motor.read()
            motor.box.do(f":78,{motor.channel},p{pulses}#")
            time.sleep(0.5)
            after = motor.read()
            assert (after[5] - before[5] - pulses) % 1024 == 0, f"{pulses} pulses: MSCNT went from {before[5]} to {after[5]}"
            assert after[1] == before[1]
        motor.set("hold_ma", CURRENTS["hold_ma"])
    finally:
        motor.set("usteps", usteps)


def test_answers_during_a_fast_move(motor):  # FW-30, FW-61
    motor.set("mode", 1)  # in mode 0 a motor can feed current back at this speed, which latches fault 8 (#548)
    motor.set(ACCEL, 20000)
    motor.set(SPEED, 20000)
    before = motor.read()[6]
    motor.move(200000)
    time.sleep(1.5)
    slowest = 0
    until = time.perf_counter() + 7
    while time.perf_counter() < until:
        since = time.perf_counter()  # time.monotonic() has steps of 15.6 ms on Windows
        motor.box.do(":60#")
        slowest = max(slowest, time.perf_counter() - since)
    if motor.read()[0] != 2:
        motor.finish()  # names the fault, if one ended the move
        pytest.fail("the move ended early")
    motor.finish()
    print(f"slowest answer {slowest * 1000:.1f} ms, {motor.read()[6] - before} steps late")
    assert slowest < 0.020
    motor.move(-200000)
    state, position, target, trusted, end, _, _ = motor.finish()
    assert (state, position, end) == (1, target, 1)


def test_a_settings_change_waits_for_the_end(motor):
    motor.set(SPEED, 1000)
    motor.move(1000)
    assert motor.box.ask(f":52,mot.{motor.channel}.speed,900#") == "ERR,8"
    assert motor.box.ask(":22#") == motor.box.ask(":24#") == "ERR,8"
    assert motor.box.do(":33#").startswith("S,2,")
    motor.halt()
    assert motor.finish()[4] == 2
    motor.set(SPEED, 900)

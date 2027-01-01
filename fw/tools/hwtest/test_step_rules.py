# SPDX-License-Identifier: GPL-3.0-or-later
"""Issue #557: what test_steps.py does with `mode` and with a motor fault. No box: a fake one answers, because the
simulator of CI has no `:78`."""
import itertools
import types

import pytest

import test_steps

FEEDBACK = 1 << 8 | 1 << 18
MOTOR = 1 << 8 | 1 << 14 | 1 << 15 | 1 << 18


class Box:
    """A box with a motor. `faults_in_mode_0` come with a move in `mode` 0, `faults_in_any_move` with every move."""

    def __init__(self, faults=0, faults_in_mode_0=0, faults_in_any_move=0, **settings):
        self.settings = {"fitted": "0", "speed": "1000", "accel": "2000", "run_ma": "300", "hold_ma": "150",
                         "mode": "0", **settings}
        self.faults, self.faults_in_mode_0, self.faults_in_any_move = faults, faults_in_mode_0, faults_in_any_move
        self.position = self.target = 0
        self.moving = False
        self.sent = []

    def ask(self, command):
        self.sent.append(command)
        name, *params = command.strip(":#").split(",")
        if name == "51":
            return self.settings[params[0].split(".")[2]]
        if name == "52":
            if self.moving:
                return "ERR,8"
            self.settings[params[0].split(".")[2]] = params[1]
        elif name == "33":
            return f"S,1,0,1,{self.faults:x}"
        elif name == "76":
            self.faults = 0
        elif name == "60":
            return "P"
        elif name == "78" and len(params) == 1:
            return f"T,{2 if self.moving else 1},{self.position},{self.target},1,1,0,0"
        elif name == "78":
            return self.move(int(params[1]))
        return "OK"

    def move(self, steps):
        if self.faults & MOTOR:
            return "ERR,21"
        if steps == 0:
            self.moving = False
            return "OK"
        self.target = self.position + steps
        faults = self.faults_in_any_move | (self.faults_in_mode_0 if self.settings["mode"] == "0" else 0)
        if faults:
            self.faults = faults  # the move is over at once
        else:
            self.position = self.target
        return "OK"

    def do(self, command):
        answer = self.ask(command)
        assert not answer.startswith("ERR"), f"{command} answered {answer}"
        return answer


@pytest.fixture(autouse=True)
def no_waiting(monkeypatch):
    clock = itertools.count(0.0, 0.001)
    monkeypatch.setattr(test_steps, "time", types.SimpleNamespace(
        sleep=lambda seconds: None, monotonic=lambda: next(clock), perf_counter=lambda: next(clock)))


def fixture(box):
    """The `motor` fixture of test_steps.py as pytest runs it: (motor, teardown)."""
    steps = test_steps.motor.__wrapped__(box, types.SimpleNamespace(getoption={"--move": 1}.__getitem__))
    motor = next(steps)

    def teardown():
        with pytest.raises(StopIteration):
            next(steps)

    return motor, teardown


class StillMoving(Box):
    """A move without a fault goes on until it is halted."""

    def move(self, steps):
        answer = super().move(steps)
        if answer == "OK" and steps and not self.faults:
            self.moving = True
        return answer

    def ask(self, command):
        answer = super().ask(command)
        if command == ":60#":
            self.modes_in_the_move.add(self.settings["mode"])
        return answer

    def __init__(self, **settings):
        super().__init__(**settings)
        self.modes_in_the_move = set()


@pytest.mark.parametrize("before", ["0", "1"])
def test_the_mode_from_before_is_back_after_the_fast_move_failed(before):
    box = StillMoving(mode=before)
    motor, teardown = fixture(box)
    with pytest.raises(AssertionError):  # a move that never ends: the test gives up
        test_steps.test_answers_during_a_fast_move(motor)
    assert box.modes_in_the_move == {"1"}
    box.moving = False
    teardown()
    assert box.settings["mode"] == before


def test_a_move_that_ends_with_a_fault_names_the_bits():
    box = Box(faults_in_mode_0=FEEDBACK)
    motor, teardown = fixture(box)
    motor.move(1000)
    with pytest.raises(pytest.fail.Exception, match="faults 40100: bits 8, 18"):
        motor.finish()
    teardown()  # said once: the teardown does not fail the test again
    assert box.faults == 0 and ":76,1#" in box.sent


def test_a_fast_move_that_ends_early_names_the_bits():
    box = Box(faults_in_any_move=FEEDBACK)
    motor, teardown = fixture(box)
    with pytest.raises(pytest.fail.Exception, match="faults 40100: bits 8, 18"):
        test_steps.test_answers_during_a_fast_move(motor)
    teardown()
    assert box.faults == 0 and box.settings["mode"] == "0"


def test_feedback_that_no_move_saw_is_cleared_and_fails_the_test():
    box = Box()
    motor, teardown = fixture(box)
    box.faults = FEEDBACK
    with pytest.raises(pytest.fail.Exception, match="faults 40100: bits 8, 18"):
        teardown()
    assert box.faults == 0 and box.settings == Box().settings


# A short or a driver fault: `:76,1#` would switch the supply on into it again.
OTHERS = [1 << 8, 1 << 14, 1 << 15, FEEDBACK | 1 << 14, FEEDBACK | 1 << 15]


@pytest.mark.parametrize("faults", OTHERS)
def test_another_motor_fault_stays_latched_and_no_later_test_powers_into_it(faults):
    box = Box(faults_in_any_move=faults)
    motor, teardown = fixture(box)
    motor.move(1000)
    with pytest.raises(pytest.fail.Exception, match=f"faults {faults:x}: .*until the restart.*check the wiring before"):
        motor.finish()
    teardown()
    assert box.faults == faults and box.settings == Box().settings and ":76,1#" not in box.sent
    box.sent.clear()
    with pytest.raises(pytest.fail.Exception, match="until the restart.*check the wiring before"):
        fixture(box)
    assert not any(c.startswith((":52", ":76")) for c in box.sent)


def test_another_motor_fault_that_no_move_saw_stays_latched():
    box = Box()
    motor, teardown = fixture(box)
    box.faults = 1 << 8
    with pytest.raises(pytest.fail.Exception, match="faults 100: bits 8.*check the wiring"):
        teardown()
    assert box.faults == 1 << 8 and box.settings == Box().settings and ":76,1#" not in box.sent


def test_a_refused_move_names_the_bits():
    box = Box()
    motor, teardown = fixture(box)
    box.faults = 1 << 8  # a short that latched before the first move
    with pytest.raises(pytest.fail.Exception, match="ERR,21: motor faults 100: bits 8.*check the wiring"):
        motor.move(1)
    teardown()  # said once


def test_a_fault_from_before_the_test_stays_and_fails_it():
    box = Box(faults=1 << 8)
    with pytest.raises(pytest.fail.Exception, match="faults 100: bits 8"):
        fixture(box)
    assert box.faults == 1 << 8 and box.settings == Box().settings
    assert not any(c.startswith((":52", ":76")) for c in box.sent)


def test_other_faults_are_none_of_its_business():
    box = Box(faults=1 << 10)  # the Flat Panel Port
    motor, teardown = fixture(box)
    motor.move(1)
    teardown()
    assert box.faults == 1 << 10 and ":76,1#" not in box.sent

# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the simulator: python -m pytest fw/sim/tests, after pio run -d fw -e sim. Need pyserial."""
import subprocess
import sys
from pathlib import Path

import pytest

FW = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(FW / "tools"))
from upbox import UpBox  # noqa: E402

# How long a test waits for an answer before it gives up. No limit of the box: those are in its own time.
UpBox.ask.__defaults__ = UpBox.do.__defaults__ = (10.0,)
UpBox.read_answer.__defaults__ = (10.0, "")
# The hardware tests that compare the time of the PC with the 20 ms of FW-61: a busy PC takes longer.
# test_the_box_answers_without_waiting has their commands, in the time of the box.
NOT_PC_TIME = "not test_answers_within_20_ms and not test_housekeeping_is_fast"
PROGRAM = FW / ".pio" / "build" / "sim" / ("program.exe" if sys.platform == "win32" else "program")


def pytest_addoption(parser):
    parser.addoption("--simulator", default=str(PROGRAM), help="the program to test")


class Simulator:
    def __init__(self, program, *args):
        self.process = subprocess.Popen([program, "--port", "0", *args], stdin=subprocess.PIPE,
                                        stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True)
        self.greeting = self.process.stdout.readline()
        self.address = next((w for w in self.greeting.split() if w.startswith("socket://127.")), None)
        assert self.address, f"no address in {self.greeting!r}"
        self.port = int(self.address.rpartition(":")[2])

    def line(self, text):
        """A load or a fault (sim/README.md)."""
        self.process.stdin.write(text + "\n")
        self.process.stdin.flush()

    def act(self, *texts):
        """Lines that have acted when this returns: the time of the box then, in ms."""
        self.line("\n".join((*texts, "time")))
        while answer := self.process.stdout.readline():
            if answer.startswith("time "):
                return int(answer.split()[1])
        raise AssertionError("the simulator ended")

    def hold(self):
        """From here on the time of the box goes on only for lines, so nothing depends on how busy the PC is."""
        self.act("hold")
        return self

    def wait(self, seconds):
        """So long of the time of the box."""
        ms = round(seconds * 1000)
        return self.act(f"wait {ms}") if ms else self.act()

    def until(self, what, timeout=5):
        """`what()` becomes true; returns how many seconds of the box that took, to 5 ms or 5 %."""
        since, passed = self.act(), 0
        while not what():
            assert passed < timeout, f"not within {timeout} s of the box"
            passed = (self.wait(max(0.005, passed / 20)) - since) / 1000
        return passed

    def kill(self):
        self.process.kill()  # no chance to tidy up: the same as pulling the plug
        self.process.wait()
        self.errors = self.process.stderr.read()
        print(self.errors, end="")
        self.process.stdout.close()
        self.process.stderr.close()
        self.process.stdin.close()


@pytest.fixture(scope="session")
def program(pytestconfig):
    path = pytestconfig.getoption("--simulator")
    assert Path(path).exists(), f"{path} is missing: pio run -d fw -e sim"
    return path


@pytest.fixture
def start(program):
    running = []

    def start_one(*args):
        running.append(Simulator(program, *map(str, args)))
        return running[-1]

    yield start_one
    for s in running:
        if s.process.poll() is None:
            s.kill()

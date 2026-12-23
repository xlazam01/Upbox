# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests of the simulator: python -m pytest fw/sim/tests, after pio run -d fw -e sim. Need pyserial."""
import subprocess
import sys
from pathlib import Path

import pytest

FW = Path(__file__).resolve().parents[2]
sys.path.insert(0, str(FW / "tools"))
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

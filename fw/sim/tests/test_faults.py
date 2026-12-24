# SPDX-License-Identifier: GPL-3.0-or-later
"""Issue #335: the fault lines, the time factor and the pseudo terminal of the simulator."""
import itertools
import os
import subprocess
import sys
import time

import pytest
import serial
from conftest import FW
from upbox import UpBox, UpBoxError

linux = pytest.mark.skipif(sys.platform != "linux", reason="a pseudo terminal needs Linux")
GONE = (serial.SerialException, UpBoxError, OSError)
POWER_ON, SOFTWARE_RESET = "R,C,0,0", "R,14,6,0"
EEPROM_FAULT = 1 << 4
marks = itertools.cycle(range(1001, 1100))


def until(what, timeout=5):
    """`what()` becomes true; returns how many seconds that took."""
    since = time.monotonic()
    while not what():
        assert time.monotonic() - since < timeout
        time.sleep(0.002)
    return time.monotonic() - since


def raw(box, seconds=0.3):
    """Everything that arrives in that time."""
    end, got = time.monotonic() + seconds, b""
    while time.monotonic() < end:
        got += box.serial.read(100)
    return got


def lines(sim, box, *texts):
    """Lines that have taken effect when this returns: the load of the Host Output comes last."""
    ma = next(marks)
    for text in (*texts, f"load 1 {ma}"):
        sim.line(text)
    until(lambda: box.do(":60#").startswith(f"P,3,1,{ma},"))


def errors(sim, *texts):
    """What the simulator reports for these lines. Needs no Host: a line it does not know comes last."""
    for text in (*texts, "end-of-lines"):
        sim.line(text)
    got = ""
    while "end-of-lines" not in got:
        line = sim.process.stderr.readline()
        assert line, "the simulator ended"
        got += line
    return got


def is_open(box):
    try:
        box.serial.write(b":25#")
        box.serial.read(1)
        return True
    except GONE:
        return False


def reopen(sim, timeout=5):
    end = time.monotonic() + timeout
    while True:
        try:
            return UpBox(sim.address)
        except GONE:
            assert time.monotonic() < end, "the box did not come back"
            time.sleep(0.02)


# Link faults


def test_silent_runs_commands_but_never_answers(start):
    sim = start()
    with UpBox(sim.address) as box:
        sim.line("silent")
        time.sleep(0.2)
        box.serial.write(b":61,2,1#")
        assert raw(box) == b""
        sim.line("silent off")
        time.sleep(0.2)
        assert box.do(":60#") == "P,3,1,1500,1,800,0,0"  # still identified, and the output is on


def test_garbage_is_not_ascii(start):
    sim = start()
    with UpBox(sim.address) as box:
        sim.line("garbage")
        time.sleep(0.2)
        box.serial.write(b":25#")
        assert raw(box) == bytes([ord("O") | 0x80, ord("K") | 0x80]) + b"#"
        sim.line("garbage off")
        time.sleep(0.2)
        assert box.do(":25#") == "OK"


def test_nohash_leaves_the_end_out(start):
    sim = start()
    with UpBox(sim.address) as box:
        sim.line("nohash")
        time.sleep(0.2)
        box.serial.write(b":25#")
        assert raw(box) == b"OK"
        sim.line("nohash off")
        time.sleep(0.2)
        assert box.do(":25#") == "OK"


def test_delay_holds_every_answer_and_keeps_their_order(start):
    sim = start("--speed", 20)  # the delay is real time
    with UpBox(sim.address) as box:
        sim.line("delay 400")
        time.sleep(0.2)
        since = time.monotonic()
        box.serial.write(b":25#:33#")
        assert box.read_answer() == "OK"
        assert 0.35 < time.monotonic() - since < 0.8
        assert box.read_answer().startswith("S,")
        assert time.monotonic() - since < 0.8
        sim.line("delay 0")
        time.sleep(0.2)
        since = time.monotonic()
        assert box.do(":25#") == "OK"
        assert time.monotonic() - since < 0.2


def test_a_late_answer_does_not_reach_the_next_host(start):
    sim = start()
    with UpBox(sim.address) as box:
        sim.line("delay 700")
        time.sleep(0.2)
        box.serial.write(b":25#")
    with UpBox(sim.address, identify=False) as box:
        assert raw(box, 1) == b""


# The connection and the power


def test_unplug_ends_the_connection_and_replug_locks_the_session(start):
    sim = start()
    box = UpBox(sim.address)
    box.do(":52,box.name,Kept#")
    box.do(":61,2,1#")
    sim.line("unplug")
    until(lambda: not is_open(box))
    box.close()
    with pytest.raises(GONE):
        UpBox(sim.address)
    sim.line("replug")
    with reopen(sim) as box:
        assert box.do(":51,box.name#") == "Kept"  # 12 V kept the box running
        assert box.do(":60#") == "P,3,1,1500,1,800,0,0"
    with UpBox(sim.address, identify=False) as box:
        assert box.ask(":33#") == "ERR,16"


def test_powercut_is_a_power_on(start, tmp_path):
    sim = start("--eeprom", tmp_path / "eeprom.bin")
    box = UpBox(sim.address)
    box.do(":52,box.name,Saved#")
    box.do(":52,po.3.boot,1#")
    box.do(":23#", 3)
    box.do(":52,box.name,Lost#")
    box.do(":61,2,1#")
    box.do(":61,3,0#")
    box.do(":22#")
    box.close()
    with reopen(sim) as box:
        assert box.do(":46#") == SOFTWARE_RESET
        assert box.do(":60#") == "P,3,1,1500,1,800,0,0"
        box.do(":52,box.name,Lost#")
        sim.line("powercut")
        until(lambda: not is_open(box))
    with reopen(sim) as box:
        assert box.do(":46#") == POWER_ON
        assert box.do(":51,box.name#") == "Saved"
        assert box.do(":60#") == "P,3,1,1500,0,0,1,300"  # `boot`, not the last state


def test_without_usb_and_12_v_the_box_is_off(start):
    sim = start()
    with UpBox(sim.address) as box:
        lines(sim, box, "12v 0", "12v 12000")
        box.do(":52,box.name,Lost#")
    for text in ("unplug", "12v 0", "replug"):
        sim.line(text)
    time.sleep(0.2)
    with reopen(sim) as box:
        assert box.do(":46#") == POWER_ON
        assert box.do(":51,box.name#") != "Lost"
        assert box.do(":60#") == "P,3,4,,4,,4,"


def test_12_v_goes_and_comes_back(start):  # FW-08
    sim = start()
    with UpBox(sim.address) as box:
        box.do(":61,2,1#")
        sim.line("12v 0")
        until(lambda: box.do(":60#") == "P,3,4,,4,,4,")
        assert box.do(":33#") == "S,1,0,0,0"
        assert box.ask(":61,3,1#") == "ERR,19"
        sim.line("12v 13800")
        until(lambda: box.do(":60#") == "P,3,1,1500,1,800,0,0")


@pytest.mark.parametrize("mv, good", [(10700, "0"), (10800, "1"), (10000, "1"), (9999, "0"), (15000, "1"),
                                      (15500, "1"), (15501, "0"), (15001, "0")])
def test_the_input_stage_has_hysteresis(start, mv, good):
    sim = start()
    with UpBox(sim.address) as box:
        first = 0 if mv in (10700, 10800) else 16000 if mv == 15001 else 12000
        sim.line(f"12v {first}")
        sim.line(f"12v {mv}")
        time.sleep(0.2)
        assert box.do(":33#").split(",")[3] == good


def test_a_short_that_takes_12_v_down_latches_its_output(start):  # FW-10, #326
    """Each line acts for 1 ms, so lines make a flicker of 12 V as exact as on the bench."""
    sim = start()
    with UpBox(sim.address) as box:
        box.do(":61,2,1#")
        box.do(":61,3,1#")
        time.sleep(1.2)  # 12 V has to be there for 1 s first
        sim.line("\n".join(["load 2 15000"] + ["12v 0", "12v 12000"] * 5 + ["load 2 800"]))
        until(lambda: box.do(":60#") == "P,3,1,1500,2,0,1,300")
        box.do(":62,2#")
        box.do(":61,2,1#")
        time.sleep(0.3)
        assert box.do(":60#") == "P,3,1,1500,1,800,1,300"
        sim.line("\n".join(["load 2 15000"] + ["12v 0", "12v 12000"] * 4 + ["load 2 800"]))
        time.sleep(0.3)
        assert box.do(":60#") == "P,3,1,1500,1,800,1,300"  # four times are not enough


# Damaged storage


@pytest.fixture
def saved_twice(start, tmp_path):
    """Copy a holds the first name, copy b the second."""
    sim = start("--eeprom", tmp_path / "eeprom.bin")
    with UpBox(sim.address) as box:
        for name in ("First", "Second"):
            box.do(f":52,box.name,{name}#")
            box.do(":23#", 3)
    return sim


@pytest.mark.parametrize("copy, name, fault", [("a", "Second", False), ("b", "First", False), ("both", None, True)])
def test_a_damaged_copy(saved_twice, copy, name, fault):  # FW-57, FW-58
    sim = saved_twice
    with UpBox(sim.address) as box:
        default = next(s["default"] for s in box.settings() if s["key"] == "box.name")
        lines(sim, box, f"eeprom {copy} bad")
        assert box.do(":51,box.name#") == "Second"  # it reads them only at a start
        sim.line("powercut")
        until(lambda: not is_open(box))
    with reopen(sim) as box:
        assert box.do(":51,box.name#") == (name or default)
        assert bool(int(box.do(":33#").split(",")[3], 16) & EEPROM_FAULT) == fault
        box.do(":52,box.name,Third#")  # a save repairs it
        box.do(":23#", 3)
        sim.line("powercut")
        until(lambda: not is_open(box))
    with reopen(sim) as box:
        assert box.do(":51,box.name#") == "Third"
        assert box.do(":33#").split(",")[3] == "1"


# Lines


def test_lines_for_later_issues_are_accepted_and_wrong_ones_are_not(start):
    sim = start()
    good = ["load 1 1600", "short 2", "load 2 100", "ambient -5.5 80", "ambient none", "probe 1 3.25", "probe 4 none", "inside 45 10",
            "inside none", "mcu 60"]
    bad = ["silent on", "garbage off off", "nohash 1", "delay", "delay -1", "delay 60001", "delay 5x", "unplug now",
           "replug 1", "powercut 1", "12v", "12v -1", "12v 30001", "12v 12.0", "eeprom a", "eeprom c bad",
           "eeprom a good", "ambient 5", "ambient 5 101", "ambient nan 50", "ambient x 50", "probe 0 5", "probe 5 5",
           "probe 1", "probe 1 126", "probe none", "ambient", "ambient none 1", "inside", "inside 20", "inside 126 5",
           "inside none 1", "mcu", "mcu none", "mcu 126"]
    with UpBox(sim.address) as box:
        lines(sim, box, *good, *bad)
        assert box.do(":60#").startswith("P,3,1,")
    sim.kill()
    assert sim.errors.splitlines() == [f"not understood: {b}" for b in bad]


# The time factor


def test_speed_makes_the_box_faster_and_not_less_exact(start):
    sim = start("--speed", 10)
    with UpBox(sim.address) as box:
        box.do(":52,po.2.retry,1#")
        box.do(":61,2,1#")
        time.sleep(0.1)
        lines(sim, box, "load 2 3500")
        latched = until(lambda: box.do(":60#").split(",")[4] == "2")
        assert latched < 0.4  # 2 s
        assert 2.5 < until(lambda: box.do(":60#").split(",")[4] == "1") < 3.5  # the retry after 30 s


@pytest.mark.parametrize("args", [["--speed", "0"], ["--speed", "1001"], ["--speed", "2x"], ["--speed"], ["--pty"]])
def test_wrong_options(program, args):
    r = subprocess.run([program, "--port", "0", *args], capture_output=True, text=True, timeout=10)
    assert r.returncode == 2 and "usage" in r.stderr


# The pseudo terminal


@pytest.fixture
def terminal(start, tmp_path):
    link = tmp_path / "upbox"
    sim = start("--pty", link)
    assert str(link) in sim.greeting
    return sim, str(link)


@linux
def test_opening_the_terminal_locks_the_session(terminal):
    _, link = terminal
    for _ in range(50):
        port = os.open(link, os.O_RDWR | os.O_NOCTTY)  # at once after the last one closed, and with no settings
        os.write(port, b":33#:32#:33#")
        answers = b""
        while answers.count(b"#") < 3:
            answers += os.read(port, 200)
        assert answers.startswith(b"ERR,16#UPBOX,") and b"#S," in answers
        os.close(port)


@linux
def test_a_second_opening_locks_too(terminal):
    _, link = terminal
    with UpBox(link) as box:
        assert box.ask(":33#").startswith("S,")
        os.close(os.open(link, os.O_RDWR | os.O_NOCTTY))
        assert box.ask(":33#") == "ERR,16"


@linux
def test_new_port_settings_lock_the_session(terminal):
    _, link = terminal
    with UpBox(link) as box:
        box.serial.baudrate = 9600
        assert box.ask(":33#") == "ERR,16"
        box.identify()
        assert box.ask(":33#").startswith("S,")


@linux
def test_the_terminal_and_tcp_are_one_port(terminal):
    sim, link = terminal
    first = UpBox(sim.address)
    with UpBox(link) as box:
        until(lambda: not is_open(first))
        first.close()
        with pytest.raises(GONE):
            UpBox(sim.address)
        assert box.ask(":33#").startswith("S,")
    with reopen(sim) as box:
        assert box.do(":25#") == "OK"


@linux
@pytest.mark.parametrize("line", ["unplug", "powercut"])
def test_the_terminal_goes_with_the_cable(terminal, line):
    sim, link = terminal
    box = UpBox(link)
    sim.line(line)
    until(lambda: not is_open(box))
    box.close()
    if line == "unplug":
        assert not os.path.lexists(link)
        sim.line("replug")
    until(lambda: os.path.exists(link))
    with UpBox(link) as box:
        assert box.do(":46#") == POWER_ON


@linux
@pytest.mark.parametrize("command", [":22#", ":31#"])
def test_a_restart_answers_then_the_terminal_goes(terminal, command):
    _, link = terminal
    with UpBox(link) as box:
        assert box.ask(command) == "OK"
        until(lambda: not is_open(box))
    until(lambda: os.path.exists(link))
    with UpBox(link) as box:
        assert box.do(":46#") == SOFTWARE_RESET


@linux
def test_the_link_of_a_killed_simulator_is_replaced_and_a_file_is_not(start, program, tmp_path):
    link = tmp_path / "upbox"
    start("--pty", link).kill()
    assert os.path.lexists(link)
    start("--pty", link)
    with UpBox(str(link)) as box:
        assert box.do(":25#") == "OK"

    file = tmp_path / "notes.txt"
    file.write_text("mine")
    r = subprocess.run([program, "--port", "0", "--pty", str(file)], capture_output=True, text=True, timeout=10)
    assert r.returncode == 1 and "not a link to a terminal" in r.stderr
    assert file.read_text() == "mine"


@linux
def test_a_link_in_use_is_refused(terminal, program):
    sim, link = terminal
    target = os.readlink(link)
    r = subprocess.run([program, "--port", "0", "--pty", link], capture_output=True, text=True, timeout=10,
                       stdin=subprocess.DEVNULL)
    assert r.returncode == 1 and "in use" in r.stderr
    assert os.readlink(link) == target
    with UpBox(link) as box:
        assert box.do(":25#") == "OK"


@linux
def test_a_link_taken_while_unplugged_stays_with_its_new_owner(terminal, start):
    first, link = terminal
    errors(first, "unplug")
    assert not os.path.lexists(link)
    start("--pty", link)
    target = os.readlink(link)
    assert "in use" in errors(first, "replug", "unplug", "replug", "powercut")
    assert os.readlink(link) == target
    with UpBox(link) as box:
        assert box.do(":25#") == "OK"


@linux
def test_unplug_leaves_a_link_that_is_not_its_own(terminal):
    sim, link = terminal
    master, other = os.openpty()
    os.unlink(link)
    os.symlink(os.ttyname(other), link)
    errors(sim, "unplug")
    assert os.readlink(link) == os.ttyname(other)
    os.close(master)
    os.close(other)


@linux
def test_hardware_tests_on_the_terminal(terminal):
    sim, link = terminal
    r = subprocess.run([sys.executable, "-m", "pytest", "-v", "-rs", "-p", "no:cacheprovider",
                        str(FW / "tools" / "hwtest"), "--port", link], capture_output=True, text=True)
    print(r.stdout, r.stderr)
    assert r.returncode == 0
    assert sim.process.poll() is None


@pytest.mark.skipif(sys.platform == "linux", reason="Linux has one")
def test_a_terminal_is_refused_elsewhere(program, tmp_path):
    r = subprocess.run([program, "--port", "0", "--pty", str(tmp_path / "x")], capture_output=True, text=True, timeout=10)
    assert r.returncode == 1 and "needs Linux" in r.stderr

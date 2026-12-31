# SPDX-License-Identifier: GPL-3.0-or-later
"""Issue #335: the fault lines, the time factor and the pseudo terminal of the simulator."""
import os
import signal
import subprocess
import sys
import time

import pytest
import serial
from conftest import FW, NOT_PC_TIME
from upbox import UpBox, UpBoxError

linux = pytest.mark.skipif(sys.platform != "linux", reason="a pseudo terminal needs Linux")
GONE = (serial.SerialException, UpBoxError, OSError)
POWER_ON, SOFTWARE_RESET = "R,C,0,0", "R,14,6,0"
EEPROM_FAULT = 1 << 4


def until(what, timeout=30):
    """`what()` becomes true. The time is that of the PC, so it is no limit, only when to give up."""
    end = time.monotonic() + timeout
    while not what():
        assert time.monotonic() < end
        time.sleep(0.002)


def raw(box, size=0, seconds=0.3):
    """`size` bytes, however late a busy PC brings them, and everything that arrives in `seconds` after them."""
    got, give_up = b"", time.monotonic() + 30
    while len(got) < size and time.monotonic() < give_up:
        got += box.serial.read(100)
    end = time.monotonic() + seconds
    while time.monotonic() < end:
        got += box.serial.read(100)
    return got


def errors(sim, *texts):
    """What the simulator reports for these lines. Needs no Host: a line it does not know comes last."""
    for text in (*texts, "end-of-lines"):
        sim.line(text)
    got = ""
    with sim.or_kill():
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


def reopen(sim, timeout=30):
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
        sim.act("silent")
        box.serial.write(b":61,2,1#")
        sim.sync()
        assert raw(box) == b""
        sim.act("silent off")
        assert box.do(":60#") == "P,3,1,1500,1,800,0,0"  # still identified, and the output is on


def test_garbage_is_not_ascii(start):
    sim = start()
    with UpBox(sim.address) as box:
        sim.act("garbage")
        box.serial.write(b":25#")
        assert raw(box, 3) == bytes([ord("O") | 0x80, ord("K") | 0x80]) + b"#"
        sim.act("garbage off")
        assert box.do(":25#") == "OK"


def test_nohash_leaves_the_end_out(start):
    sim = start()
    with UpBox(sim.address) as box:
        sim.act("nohash")
        box.serial.write(b":25#")
        assert raw(box, 2) == b"OK"
        sim.act("nohash off")
        assert box.do(":25#") == "OK"


def test_delay_holds_every_answer_and_keeps_their_order(start):
    sim = start("--speed", 20)  # the delay is real time
    with UpBox(sim.address) as box:
        def both():
            since = time.monotonic()
            box.serial.write(b":25#:33#")
            assert box.read_answer() == "OK"
            first = time.monotonic() - since
            assert box.read_answer().startswith("S,")
            return first, time.monotonic() - since

        def one_in_time(limit):
            """A busy PC makes answers later, never earlier: one try in time is enough."""
            tries = []
            while not tries or tries[-1][1] >= limit:
                assert len(tries) < 20, tries
                tries.append(both())
            return tries

        sim.act("delay 400")
        assert all(first > 0.35 for first, _ in one_in_time(0.8))
        sim.act("delay 0")
        one_in_time(0.2)


def test_a_late_answer_does_not_reach_the_next_host(start):
    sim = start()
    with UpBox(sim.address) as box:
        sim.act("delay 700")
        box.serial.write(b":25#")
        sim.sync()
    with UpBox(sim.address, identify=False) as box:
        assert raw(box, seconds=1) == b""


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
    box.do(":23#")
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
        sim.act("12v 0", "12v 12000")
        box.do(":52,box.name,Lost#")
    sim.act("unplug", "12v 0", "replug")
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


@pytest.mark.parametrize("mv, good", [(10199, "0"), (10200, "1"), (9850, "1"), (9849, "0"), (15000, "1"),
                                      (15600, "1"), (15601, "0"), (15001, "0")])
def test_the_input_stage_has_hysteresis(start, mv, good):  # its own limits; test_input.py has those of the firmware
    sim = start()
    with UpBox(sim.address) as box:
        first = 0 if mv in (10199, 10200) else 15700 if mv == 15001 else 12000
        sim.act(f"12v {first}", f"12v {mv}", "wait 200")
        assert box.do(":33#").split(",")[3] == good


def test_a_short_that_takes_12_v_down_latches_its_output(start):  # FW-10, #326
    """Each line acts for 1 ms, so lines make a flicker of 12 V as exact as on the bench."""
    sim = start().hold()  # else a line that comes late makes the flicker longer
    with UpBox(sim.address) as box:
        box.do(":61,2,1#")
        box.do(":61,3,1#")
        sim.act("wait 1200")  # 12 V has to be there for 1 s first
        sim.act("load 2 15000", *["12v 0", "12v 12000"] * 5, "load 2 800")
        sim.until(lambda: box.do(":60#") == "P,3,1,1500,2,0,1,300")
        box.do(":62,2#")
        box.do(":61,2,1#")
        sim.act("wait 300")
        assert box.do(":60#") == "P,3,1,1500,1,800,1,300"
        sim.act("load 2 15000", *["12v 0", "12v 12000"] * 4, "load 2 800")
        sim.act("wait 300")
        assert box.do(":60#") == "P,3,1,1500,1,800,1,300"  # four times are not enough


@pytest.mark.parametrize("loss", [("12v 0", "12v 12000"),
                                  ("12v 7000", "load 2 800", "12v 12000", "load 2 15000")])
def test_every_loss_of_12_v_counts_whenever_it_starts(start, loss):  # FW-10, #498
    """The input is measured every 100 ms. A loss in which that happened did not count, so a short did not latch.
    One that was measured below 9 V hid the next ones for 0.1 s (#504)."""
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":61,2,1#")
        sim.act("wait 1200")
        for ms in range(100):
            for losses, state in (4, "1,800"), (5, "2,0"):
                sim.act(f"wait {(ms - sim.act()) % 100 + 100}")
                sim.act("load 2 15000", *loss * losses, "load 2 800", "wait 150")
                assert box.do(":60#") == f"P,3,1,1500,{state},0,0", (ms, losses)
            box.do(":62,2#")
            box.do(":61,2,1#")
            sim.act("wait 300")


@pytest.mark.parametrize("ma, on, off, trips", [(6000, 6, 4, True), (15000, 9, 25, True), (6400, 5, 5, False), (15000, 5, 21, False)])
def test_a_pulsed_load_is_judged_by_its_balance(start, ma, on, off, trips):  # FW-10, #457: 3 A output, level 3.3 A
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":61,2,1#")
        sim.act("wait 300")
        period = [f"load 2 {ma}", *[f"wait {on - 1}"] * (on > 1), "load 2 0", f"wait {off - 1}"]
        seconds = 2.1 if trips else 10
        since = sim.act()
        while sim.act(*period * 10) - since < seconds * 1000:
            pass
        assert box.do(":60#").split(",")[4] == ("2" if trips else "1")


# Damaged storage


@pytest.fixture
def saved_twice(start, tmp_path):
    """Copy a holds the first name, copy b the second."""
    sim = start("--eeprom", tmp_path / "eeprom.bin")
    with UpBox(sim.address) as box:
        for name in ("First", "Second"):
            box.do(f":52,box.name,{name}#")
            box.do(":23#")
    return sim


@pytest.mark.parametrize("copy, name, fault", [("a", "Second", False), ("b", "First", False), ("both", None, True)])
def test_a_damaged_copy(saved_twice, copy, name, fault):  # FW-57, FW-58
    sim = saved_twice
    with UpBox(sim.address) as box:
        default = next(s["default"] for s in box.settings() if s["key"] == "box.name")
        sim.act(f"eeprom {copy} bad")
        assert box.do(":51,box.name#") == "Second"  # it reads them only at a start
        sim.line("powercut")
        until(lambda: not is_open(box))
    with reopen(sim) as box:
        assert box.do(":51,box.name#") == (name or default)
        assert bool(int(box.do(":33#").split(",")[3], 16) & EEPROM_FAULT) == fault
        box.do(":52,box.name,Third#")  # a save repairs it
        box.do(":23#")
        sim.line("powercut")
        until(lambda: not is_open(box))
    with reopen(sim) as box:
        assert box.do(":51,box.name#") == "Third"
        assert box.do(":33#").split(",")[3] == "1"


# Lines


def test_lines_for_later_issues_are_accepted_and_wrong_ones_are_not(start):
    sim = start()
    good = ["load 1 1600", "short 2", "load 2 100", "ambient -5.5 80", "ambient none", "probe 1 3.25", "probe 4 none", "inside 45 10",
            "inside none", "mcu 60", "eeprom silent", "eeprom ok"]
    bad = ["silent on", "garbage off off", "nohash 1", "delay", "delay -1", "delay 60001", "delay 5x", "unplug now",
           "replug 1", "powercut 1", "12v", "12v -1", "12v 30001", "12v 12.0", "eeprom a", "eeprom c bad",
           "eeprom a good", "eeprom", "eeprom silent off", "ambient 5", "ambient 5 101", "ambient nan 50", "ambient x 50", "probe 0 5", "probe 5 5",
           "probe 1", "probe 1 126", "probe none", "ambient", "ambient none 1", "inside", "inside 20", "inside 126 5",
           "inside none 1", "mcu", "mcu none", "mcu 126", "hold on", "wait", "wait 0", "wait 86400001", "time 1"]
    with UpBox(sim.address) as box:
        sim.act(*good, *bad)
        assert box.do(":60#").startswith("P,3,1,")
    sim.kill()
    assert sim.errors.splitlines() == [f"not understood: {b}" for b in bad]


# The time factor


@pytest.mark.parametrize("speed", [1, 10, 1000])
def test_the_box_runs_at_its_speed(start, speed):
    """Never faster, and as fast in at least one look: a busy PC can only delay it. At 1000 a PC may be too slow."""
    begin = time.perf_counter()  # monotonic() goes in steps of 15.6 ms on Windows: the box would look too fast
    sim = start("--speed", speed)
    since, ms = time.perf_counter(), sim.act()
    give_up = since + 60
    while True:
        time.sleep(0.5)
        before, now = time.perf_counter(), sim.act()
        assert now <= (time.perf_counter() - begin) * 1000 * speed
        if speed == 1000 or now - ms >= (before - since) * 1000 * speed * 0.8 - 100:
            break
        since, ms = time.perf_counter(), sim.act()
        assert since < give_up, "too slow"


def test_speed_does_not_make_the_box_less_exact(start):
    sim = start("--speed", 10)
    with UpBox(sim.address) as box:
        box.do(":52,po.2.retry,1#")
        box.do(":61,2,1#")

        def after(*texts):
            """The state of Power Output 2 after these lines. The box stands still while it is read."""
            sim.act("hold off", *texts, "hold")
            return box.do(":60#").split(",")[4]

        assert after("wait 1000", "load 2 3500", "wait 1500") == "1"
        assert after("wait 1000") == "2"  # latched after 2 s
        assert after("wait 25000") == "2"
        assert after("wait 5500") == "1"  # the retry after 30 s, for 1 s now; the overload is still there


@linux
def test_a_simulator_that_hangs_ends_the_test(start):
    sim = start()
    sim.limit = 1
    sim.process.send_signal(signal.SIGSTOP)
    with pytest.raises(AssertionError, match="did not react for 1 s"):
        sim.act()


@linux
@pytest.mark.parametrize("speed", [1, 1000])
def test_a_box_that_falls_behind_still_answers(start, speed):  # #498
    """The program stands still for 2 s, as on a PC that has no time for it."""
    sim = start("--speed", speed)
    with UpBox(sim.address) as box:
        begin, ms, after = time.monotonic(), sim.act(), time.monotonic()
        sim.process.send_signal(signal.SIGSTOP)
        time.sleep(2)
        sim.process.send_signal(signal.SIGCONT)
        since = time.monotonic()
        assert box.do(":25#") == "OK"
        passed = sim.act() - ms
        if speed == 1:  # it keeps real time
            until(lambda: sim.act() - ms >= (time.monotonic() - after) * 1000 - 50)
        else:  # what it missed is left out, but for 0.1 s, so it did not have to catch up before it answered
            assert passed < (since - begin - 2 + time.monotonic() - since + 0.2) * 1000 * speed


def test_a_held_box_goes_on_only_for_lines(start):
    sim = start("--speed", 1000).hold()
    with UpBox(sim.address) as box:
        now = sim.act()
        time.sleep(0.1)
        assert box.do(":25#") == "OK"
        assert sim.act() == now + 1  # a line takes 1 ms
        assert sim.act("load 1 1600", "wait 500", "load 1 1700") == now + 504
        assert box.do(":60#").startswith("P,3,1,1700,")
        sim.act("hold off")
        until(lambda: sim.act() > now + 5000)


def test_a_save_takes_its_time_of_the_box(start):
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":52,box.name,Held#")
        box.serial.write(b":25#:23#")
        assert box.read_answer() == "OK"  # so `:23#` is there too
        sim.act("wait 2")  # one page takes 5 ms
        sim.sync()
        assert raw(box) == b""
        sim.act("wait 500")
        assert box.read_answer() == "OK"


@pytest.mark.parametrize("args", [["--speed", "0"], ["--speed", "1001"], ["--speed", "2x"], ["--speed"], ["--pty"]])
def test_wrong_options(program, args):
    r = subprocess.run([program, "--port", "0", *args], capture_output=True, text=True, timeout=60)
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
    assert os.readlink(link).startswith("/dev/pts/")
    link.unlink()
    link.symlink_to("/dev/pts/99999999")  # the number of the killed one is free, so another program can have it now
    start("--pty", link)
    with UpBox(str(link)) as box:
        assert box.do(":25#") == "OK"

    file = tmp_path / "notes.txt"
    file.write_text("mine")
    r = subprocess.run([program, "--port", "0", "--pty", str(file)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 1 and "not a link to a terminal" in r.stderr
    assert file.read_text() == "mine"


@linux
def test_a_link_in_use_is_refused(terminal, program):
    sim, link = terminal
    target = os.readlink(link)
    r = subprocess.run([program, "--port", "0", "--pty", link], capture_output=True, text=True, timeout=60,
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
                        str(FW / "tools" / "hwtest"), "--port", link, "-k", NOT_PC_TIME], capture_output=True, text=True)
    print(r.stdout, r.stderr)
    assert r.returncode == 0
    assert sim.process.poll() is None


@pytest.mark.skipif(sys.platform == "linux", reason="Linux has one")
def test_a_terminal_is_refused_elsewhere(program, tmp_path):
    r = subprocess.run([program, "--port", "0", "--pty", str(tmp_path / "x")], capture_output=True, text=True, timeout=60)
    assert r.returncode == 1 and "needs Linux" in r.stderr

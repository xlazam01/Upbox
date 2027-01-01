# SPDX-License-Identifier: GPL-3.0-or-later
"""Issue #22 on the prototype, and on the simulator where no USB port is needed."""
import random
import subprocess
import time

import pytest
import serial

EEPROM_FAULT, SAFE_MODE, NOT_SAVED, NO_CRYSTAL = 1 << 4, 1 << 5, 1 << 6, 1 << 9
SOFTWARE_RESET, WATCHDOG_RESET = 1 << 4, 1 << 5


def flags(box):
    return int(box.do(":33#").split(",")[3], 16)


def wait_gone(box):
    """The port of a box that restarts must go away; then it can be opened again."""
    box.close()
    time.sleep(1.0)


def test_identity(box):
    assert box.identity["model"] == "BASE1"
    assert len(box.identity["serial"]) == 12


@pytest.mark.usb
def test_serial_matches_usb(box, usb_serial):
    assert box.identity["serial"] == usb_serial


def test_locked_until_identified(connect):
    for _ in range(3):  # also after a reopen
        with connect(identify=False) as b:
            assert b.ask(":25#") == "OK"
            assert b.ask(":33#") == "ERR,16"
            assert b.ask(":52,box.name,x#") == "ERR,16"
            assert b.identify()
            assert b.ask(":33#").startswith("S,")


@pytest.mark.usb
def test_changed_port_settings_lock_again(box):
    box.serial.baudrate = 9600
    assert box.ask(":33#") == "ERR,16"
    box.serial.dtr = True
    box.identify()
    box.serial.dtr = False
    assert box.ask(":33#") == "ERR,16"


def test_reopen_does_not_reset(connect):
    with connect() as b:
        b.do(":52,box.name,not saved#")
    with connect() as b:
        assert b.do(":51,box.name#") == "not saved"


def test_healthy(box):
    assert flags(box) & (SAFE_MODE | NO_CRYSTAL) == 0


@pytest.mark.saves
def test_name_survives_a_restart(connect, restarted):
    name = f"HIL {random.randrange(10**6)}"
    with restarted() as b:
        b.do(f":52,box.name,{name}#")
        assert flags(b) & NOT_SAVED
        b.do(":23#", 3)
        assert flags(b) & (NOT_SAVED | EEPROM_FAULT) == 0
        assert b.ask(":22#") == "OK"
        wait_gone(b)
    with connect() as b:
        assert b.do(":51,box.name#") == name
        assert flags(b) & EEPROM_FAULT == 0
        reset, _, safe = b.do(":46#").split(",")[1:]
        assert int(reset, 16) & SOFTWARE_RESET and not int(reset, 16) & WATCHDOG_RESET
        assert safe == "0"


def test_settings_list(box):
    rows = box.settings()
    keys = [r["key"] for r in rows]
    assert keys == sorted(keys) and len(set(keys)) == len(keys)
    assert all(not box.ask(f":51,{k}#").startswith("ERR") for k in keys)


def test_answers_within_20_ms(box):  # FW-61
    worst = {}
    for command in (":25#", ":32#", ":33#", ":46#", ":53,131#", ":51,box.name#", ":60#", ":90#"):
        times = []
        for _ in range(200):
            start = time.perf_counter()
            box.ask(command)
            times.append((time.perf_counter() - start) * 1000)
        worst[command] = max(times)
    print({c: round(t, 1) for c, t in worst.items()}, "ms worst of 200")
    assert max(worst.values()) < 20


def test_commands_sent_together(box):
    box.serial.write(b":25#" * 100)
    assert [box.read_answer() for _ in range(100)] == ["OK"] * 100


def test_noise_and_cut_commands(box):  # FW-62
    box.do(":52,box.name,Quiet#")
    rng = random.Random(22)
    for _ in range(300):
        # no digits, so that no command in it can be whole
        box.serial.write(bytes(b for b in rng.randbytes(60) if not 0x30 <= b <= 0x39))
        box.serial.write(b":52,box.name,Lou")
        time.sleep(0.001)
        box.serial.reset_input_buffer()
    time.sleep(0.2)
    box.serial.reset_input_buffer()
    assert box.ask(":51,box.name#") == "Quiet"


def test_host_that_never_reads(connect):
    """A full send buffer must not stop the box."""
    with connect() as b:
        with pytest.raises(serial.SerialTimeoutException):  # the box stops taking commands it cannot answer
            for _ in range(200000):  # 12 MB: a PC buffers a few MB for the simulator
                b.serial.write(b":53,5#" * 10)
    with connect() as b:
        assert b.ask(":25#") == "OK"
        assert int(b.do(":46#").split(",")[1], 16) & WATCHDOG_RESET == 0


@pytest.mark.usb
@pytest.mark.saves
def test_update_over_usb(connect, restarted, usb_serial, pytestconfig):  # FW-07
    image, dfu = pytestconfig.getoption("--bin"), pytestconfig.getoption("--dfu-util")
    if not image:
        pytest.skip("needs --bin")
    subprocess.run([dfu, "-V"], capture_output=True, check=True)  # before the box goes to its bootloader
    with open(image, "rb") as f:
        assert b"UPBOX-IMG:BASE1;" in f.read()
    with restarted() as b:
        name = b.do(":51,box.name#")
        b.do(":23#", 3)
        assert b.ask(":31#") == "OK"
        b.close()
    end = time.monotonic() + 15
    while f'serial="{usb_serial}"' not in subprocess.run([dfu, "-l"], capture_output=True, text=True).stdout:
        assert time.monotonic() < end, "the ROM bootloader did not appear"
        time.sleep(0.5)
    r = subprocess.run([dfu, "-d", "0483:df11", "-S", usb_serial, "-a", "0", "-s", "0x08000000:leave", "-D", image],
                       capture_output=True, text=True)
    assert "File downloaded successfully" in r.stdout, r.stdout + r.stderr
    with connect() as b:
        assert b.identity["model"] == "BASE1"
        assert b.do(":51,box.name#") == name

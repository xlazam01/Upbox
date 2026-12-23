# SPDX-License-Identifier: GPL-3.0-or-later
"""Issue #334: the simulator as a Host sees it."""
import socket
import subprocess
import sys
import time

import pytest
import serial
from conftest import FW
from upbox import UpBox, UpBoxError


def tool(sim, *args):
    r = subprocess.run([sys.executable, str(FW / "tools" / "upbox.py"), "--port", sim.address, *args],
                       capture_output=True, text=True)
    assert r.returncode == 0, r.stdout + r.stderr
    return r.stdout.strip()


def test_upbox_py_identifies_and_changes_settings(start):
    sim = start()
    assert "name UPBOX, model BASE1" in tool(sim, "identify")
    tool(sim, "set", "box.name", "Shed 1")
    assert tool(sim, "get", "box.name") == "Shed 1"


def test_saved_settings_survive_a_power_cut(start, tmp_path):
    file = tmp_path / "eeprom.bin"
    sim = start("--eeprom", file)
    tool(sim, "set", "box.name", "Shed 2", "--save")
    tool(sim, "set", "po.2.name", "not saved")
    sim.kill()
    assert file.stat().st_size == 32768

    sim = start("--eeprom", file)
    assert tool(sim, "get", "box.name") == "Shed 2"
    assert tool(sim, "get", "po.2.name") == ""
    assert tool(sim, "raw", ":46#") == "R,C,0,0"  # power-on


def test_outputs_follow_boot_after_a_start_and_keep_their_state_after_a_restart(start, tmp_path):
    file = tmp_path / "eeprom.bin"
    sim = start("--eeprom", file)
    with UpBox(sim.address) as box:
        assert box.do(":60#") == "P,3,1,1500,0,0,0,0"
        assert box.ask(":61,1,0#") == "ERR,18"
        box.do(":52,po.2.boot,1#")
        box.do(":23#", 3)
        box.do(":61,3,1#")
        box.do(":22#")
    with UpBox(sim.address) as box:
        assert box.do(":60#") == "P,3,1,1500,0,0,1,300"
    sim.kill()
    with UpBox(start("--eeprom", file).address) as box:
        assert box.do(":60#") == "P,3,1,1500,1,800,0,0"


def test_the_current_follows_its_gain(start):
    with UpBox(start().address) as box:
        box.do(":61,2,1#")
        box.do(":52,cal.po.2,1050#")
        assert box.do(":60#") == "P,3,1,1500,1,840,0,0"


def test_a_blank_eeprom_is_not_a_fault(start, tmp_path):
    with UpBox(start("--eeprom", tmp_path / "new.bin").address) as box:
        assert box.do(":33#") == "S,1,0,1,0"  # 12 V present, nothing else


def test_hardware_tests_with_only_the_address_changed(start, tmp_path):
    sim = start("--eeprom", tmp_path / "eeprom.bin")
    r = subprocess.run([sys.executable, "-m", "pytest", "-v", "-rs", "-p", "no:cacheprovider",
                        str(FW / "tools" / "hwtest"), "--port", sim.address], capture_output=True, text=True)
    print(r.stdout, r.stderr)
    assert r.returncode == 0
    assert sim.process.poll() is None


def test_only_loopback(start):
    sim = start()
    with UpBox(f"socket://127.0.0.1:{sim.port}") as box:
        assert box.ask(":25#") == "OK"
    if "[::1]" in sim.greeting:
        with UpBox(f"socket://[::1]:{sim.port}") as box:
            assert box.ask(":25#") == "OK"
    with socket.socket(socket.AF_INET, socket.SOCK_DGRAM) as s:
        try:
            s.connect(("192.0.2.1", 9))  # sends nothing, only picks the address other PCs see
        except OSError:
            pytest.skip("no network")
        outside = s.getsockname()[0]
    with pytest.raises(OSError):
        socket.create_connection((outside, sim.port), timeout=3).close()


def test_one_host_at_a_time(start):
    sim = start()
    with UpBox(sim.address) as first:
        with pytest.raises((serial.SerialException, UpBoxError)):
            UpBox(sim.address)
        assert first.do(":33#").startswith("S,")  # still identified
    with UpBox(sim.address) as next_one:
        assert next_one.ask(":25#") == "OK"


def test_a_host_that_reconnects_at_once_gets_in_and_is_locked(start):
    sim = start()
    for _ in range(50):
        with socket.create_connection(("127.0.0.1", sim.port), timeout=3) as s:
            s.sendall(b":33#")
            assert s.recv(100) == b"ERR,16#"
            s.sendall(b":32#")
            assert s.recv(100).startswith(b"UPBOX,")


@pytest.mark.parametrize("command", [":22#", ":31#"])
def test_restart_answers_then_hangs_up(start, command):
    sim = start()
    with UpBox(sim.address) as box:
        box.do(":52,box.name,not saved#")
        box.serial.write((command + ":25#").encode())  # nothing after a restart is run
        assert box.read_answer() == "OK"
        with pytest.raises(serial.SerialException):
            box.read_answer()
    with UpBox(sim.address) as box:
        assert box.do(":51,box.name#") == ""
        assert box.do(":46#") == "R,14,6,0"


def test_a_save_ends_when_its_host_is_gone(start, tmp_path):
    sim = start("--eeprom", tmp_path / "eeprom.bin")
    with socket.create_connection(("127.0.0.1", sim.port), timeout=3) as s:
        s.sendall(b":32#:52,box.name,Gone#:23#")
        time.sleep(0.02)
    with UpBox(sim.address) as box:
        assert box.do(":33#").split(",")[2:4] == ["0", "1"]  # no error, nothing unsaved


def test_a_port_in_use_and_a_wrong_file_are_refused(start, program, tmp_path):
    sim = start()
    r = subprocess.run([program, "--port", str(sim.port)], capture_output=True, text=True, timeout=10)
    assert r.returncode == 1 and "in use" in r.stderr

    other = tmp_path / "notes.txt"
    other.write_text("not an EEPROM")
    r = subprocess.run([program, "--port", "0", "--eeprom", str(other)], capture_output=True, text=True, timeout=10)
    assert r.returncode == 1 and "not an EEPROM image" in r.stderr
    assert other.read_text() == "not an EEPROM"

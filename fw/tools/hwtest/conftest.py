# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests on a real UpBox over USB: python -m pytest fw/tools/hwtest --port COM5
To also update the firmware: --save-settings --bin firmware.bin [--dfu-util PATH]

What a run changes: it restarts the box and changes running settings, Box Name among them.
With --switch-outputs it also switches outputs, and with --move it moves a motor. With --bin it updates the firmware,
which needs --save-settings on a real box: without it the run does not start.

What it stores: a run saves settings (`:23#`, and `:55` of a Rig Profile) only with --save-settings, on the simulator
always. Without the option, the tests that need it are skipped and the run ends with a restart, which drops the running
settings it changed. With it, the box restarts before each save, so that temporary values are not stored, the stored Box
Name and Rig Profile settings are put back, and a box without a profile then names "Before hwtest".
The box itself still stores motor positions, also without the option: see fw/tools/README.md.

The run does not start while the box has settings that are not saved.

With --port socket://127.0.0.1:8732, or the link of its --pty, they run against the simulator (fw/sim); tests marked
`usb` are skipped then. Every other port counts as a real box, other addresses too.
"""
import ipaddress
import os
import re
import sys
import time
from pathlib import Path
from urllib.parse import urlsplit

import pytest
import serial

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from upbox import UpBox, UpBoxError, find_ports  # noqa: E402


def pytest_addoption(parser):
    parser.addoption("--port", required=True)
    parser.addoption("--bin", help="also run the update test with this image; on a real box it needs --save-settings")
    parser.addoption("--dfu-util", default="dfu-util")
    parser.addoption("--save-settings", action="store_true",
                     help="also run the tests that save settings in the box (`:23#`, `:55`); the simulator always runs them")
    parser.addoption("--switch-outputs", action="store_true",
                     help="also run the tests that switch Power Outputs 2 and 3, the dew straps, the light and the fan on: know what is connected")
    parser.addoption("--move", type=int, choices=(1, 2), metavar="CHANNEL",
                     help="also run the moves on this Stepper Channel, with the image g0b1_coil: a connected motor turns")


EEPROM_FAULT, SAFE_MODE, NOT_SAVED = 1 << 4, 1 << 5, 1 << 6  # flags of `:33#`


def pytest_configure(config):
    check_options(config)
    config.addinivalue_line("markers", "usb: needs the USB port of a real box")
    config.addinivalue_line("markers", "saves: saves settings in the box (`:23#`, `:55`)")
    config.addinivalue_line("markers", "outputs: switches Power Outputs 2 and 3, the dew straps, the light or the fan on")


def is_address(port):
    """The simulator: a socket:// address on this PC, or its pseudo terminal. Other addresses, such as alt://COM5 or
    hwgrep://, open a real box."""
    if "://" not in port:
        return os.path.realpath(port).startswith("/dev/pts/")
    url = urlsplit(port)
    if url.scheme != "socket" or not url.hostname:
        return False
    if url.hostname == "localhost":
        return True
    try:
        return ipaddress.ip_address(url.hostname).is_loopback
    except ValueError:  # another host name
        return False


def may_save(config):
    return config.getoption("--save-settings") or is_address(config.getoption("--port"))


def check_options(config):
    """The update test saves, so without the option it would be skipped, and the image would look tested."""
    if config.getoption("--bin") and not may_save(config):
        raise pytest.UsageError("--bin needs --save-settings on a real box: the update test saves settings, and without "
                                "the option the image is not tested")


# What the box stores, of the text between ':' and '#' (sw/protocol/cpp/src/upbox/frame.cpp, and `case 23` and `case 55`
# of session.cpp): one space or comma may follow the number, and a byte that is not printable spoils a command. Of `:55`
# every form is refused, not only those with a CRC.
SAVE = re.compile(rb"23[ ,]?|55[\x20-\x7E]{0,60}")


class GuardedUpBox(UpBox):
    """The box of the tests. Unless saving is allowed, it does not send the '#' that completes a `:23` or `:55`, also not
    in raw bytes or when the command is split over writes."""

    def __init__(self, port, identify, saving):
        super().__init__(port, identify=False)
        if not saving:
            write = self.serial.write
            begun = b""  # the command that the box has got without its '#'

            def guarded(data):
                nonlocal begun
                data = serial.to_bytes(data)
                stream = begun + data
                for command in re.findall(rb":([^:#]*)#", stream):
                    if SAVE.fullmatch(command):
                        pytest.fail(f"{b':' + command + b'#'!r} would save settings in the box, which needs "
                                    "--save-settings: mark the test with @pytest.mark.saves", pytrace=False)
                written = write(data)
                rest = re.search(rb":[^:#]*\Z", stream)
                begun = rest[0][:64] if rest else b""  # 64: enough to see that it is too long for the box
                return written

            self.serial.write = guarded
        if identify:
            try:
                self.identify()
            except UpBoxError:
                self.close()
                raise


def pytest_collection_modifyitems(config, items):
    if not may_save(config):
        for item in items:
            if item.get_closest_marker("saves"):
                item.add_marker(pytest.mark.skip(reason="needs --save-settings: it saves settings in the box"))
    if is_address(config.getoption("--port")):
        for item in items:
            if item.get_closest_marker("usb"):
                item.add_marker(pytest.mark.skip(reason="needs the USB port of a real box"))
    elif not config.getoption("--switch-outputs"):
        for item in items:
            if item.get_closest_marker("outputs"):
                item.add_marker(pytest.mark.skip(reason="needs --switch-outputs"))


@pytest.fixture(scope="session")
def usb_serial(pytestconfig):
    """The serial number in the USB descriptor. None for the simulator, which has no descriptor."""
    if is_address(pytestconfig.getoption("--port")):
        return None
    port = pytestconfig.getoption("--port").upper()
    found = [p.serial_number for p in find_ports() if p.device.upper() == port]
    assert found, f"no UpBox on {port}"
    return found[0]


@pytest.fixture(scope="session")
def connect(usb_serial, pytestconfig):
    """Opens the box, wherever its port is now, waiting for it after a restart."""

    def open_box(identify=True, timeout=15):
        end = time.monotonic() + timeout
        while True:
            if usb_serial is None:
                ports = [pytestconfig.getoption("--port")]
            else:
                ports = [p.device for p in find_ports() if p.serial_number == usb_serial]
            try:
                if ports:
                    return GuardedUpBox(ports[0], identify, may_save(pytestconfig))
            except serial.SerialException:
                pass
            assert time.monotonic() < end, "the box did not come back"
            time.sleep(0.2)

    return open_box


@pytest.fixture
def box(connect):
    with connect() as b:
        yield b


def flags(box):
    return int(box.do(":33#").split(",")[3], 16)


def restart(connect):
    """Restarts the box with `:22#`: the running settings are then the stored ones."""
    with connect() as b:
        end = time.monotonic() + 3
        # ERR,8 also while the box stores a motor position: PROTOCOL says to send it again
        while (answer := b.ask(":22#")) == "ERR,8" and time.monotonic() < end:
            time.sleep(0.2)
    if answer != "OK":
        pytest.fail(f"the box refused to restart (`:22#`: {answer}). Nothing was saved. The running settings that "
                    "this run changed are still in use: restart the box yourself", pytrace=False)
    time.sleep(1.0)  # the port of a box that restarts must go away


@pytest.fixture(scope="session")
def restarted(connect):
    """Call it before each `:23#`. It restarts the box and returns it open, holding its stored settings only: set
    what you mean to store, and save. It fails instead if a save could store something else."""

    def open_restarted():
        restart(connect)
        b = connect()
        now = flags(b)
        wrong = [text for bit, text in ((SAFE_MODE, "is in safe mode"), (EEPROM_FAULT, "has an EEPROM fault"),
                                        (NOT_SAVED, "still has unsaved settings")) if now & bit]
        if wrong:
            b.close()
            pytest.fail(f"after a restart the box {' and '.join(wrong)}: nothing was saved", pytrace=False)
        return b

    return open_restarted


@pytest.fixture(scope="session", autouse=True)
def leave_the_settings(pytestconfig, connect, restarted):
    """Refuses a box with unsaved settings. At the end drops what the run changed, and puts a saved Box Name back."""
    saving = may_save(pytestconfig)
    with connect() as b:
        now = flags(b)
        name = b.do(":51,box.name#")
    if now & NOT_SAVED:
        pytest.exit("The box has settings that are not saved, and the tests restart it, which would lose them. Keep "
                    "them with `python fw/tools/upbox.py save`, or drop them with `python fw/tools/upbox.py raw :22#`. "
                    "Then run the tests again. Nothing was changed.", returncode=1)
    if saving and now & (SAFE_MODE | EEPROM_FAULT):
        pytest.exit("The box is in safe mode or has an EEPROM fault, so it does not show its stored settings. Restart "
                    "it with `python fw/tools/upbox.py raw :22#`, and if that does not help, find the fault first. "
                    "Nothing was changed.", returncode=1)
    yield
    if not saving:
        restart(connect)
        return
    with restarted() as b:
        if b.do(":51,box.name#") != name:
            b.do(f":52,box.name,{name}#")
            b.do(":23#", 3)

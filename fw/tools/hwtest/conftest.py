# SPDX-License-Identifier: GPL-3.0-or-later
"""Tests on a real UpBox over USB: python -m pytest fw/tools/hwtest --port COM5 [--bin firmware.bin --dfu-util PATH]

They write Box Name (put back at the end) and reboot the box. With --bin they also update the firmware.
With --port socket://127.0.0.1:8732, or the link of its --pty, they run against the simulator (fw/sim); tests marked
`usb` are skipped then.
"""
import os
import sys
import time
from pathlib import Path

import pytest
import serial

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))
from upbox import UpBox, find_ports  # noqa: E402


def pytest_addoption(parser):
    parser.addoption("--port", required=True)
    parser.addoption("--bin", help="also run the update test with this image")
    parser.addoption("--dfu-util", default="dfu-util")
    parser.addoption("--switch-outputs", action="store_true",
                     help="also run the tests that switch Power Outputs 2 and 3, the dew straps, the light and the fan on: know what is connected")
    parser.addoption("--move", type=int, choices=(1, 2), metavar="CHANNEL",
                     help="also run the moves on this Stepper Channel, with the image g0b1_coil: a connected motor turns")


def pytest_configure(config):
    config.addinivalue_line("markers", "usb: needs the USB port of a real box")
    config.addinivalue_line("markers", "outputs: switches Power Outputs 2 and 3, the dew straps, the light or the fan on")


def is_address(port):
    """The simulator, over TCP or on its pseudo terminal."""
    return "://" in port or os.path.realpath(port).startswith("/dev/pts/")


def pytest_collection_modifyitems(config, items):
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
                    return UpBox(ports[0], identify)
            except serial.SerialException:
                pass
            assert time.monotonic() < end, "the box did not come back"
            time.sleep(0.2)

    return open_box


@pytest.fixture
def box(connect):
    with connect() as b:
        yield b


@pytest.fixture(scope="session", autouse=True)
def keep_box_name(connect):
    with connect() as b:
        name = b.do(":51,box.name#")
    yield
    with connect() as b:
        b.do(f":52,box.name,{name}#")
        b.do(":23#", 3)

# SPDX-License-Identifier: GPL-3.0-or-later
"""The rules of conftest.py that keep a real box from saving. No box: pyserial's loop:// sends back what it gets."""
import types

import pytest

import conftest


def config(port, save=False, switch=False, image=None):
    options = {"--port": port, "--save-settings": save, "--switch-outputs": switch, "--bin": image}
    return types.SimpleNamespace(getoption=options.__getitem__)


class Item:
    def __init__(self, marker):
        self.marker, self.skips = marker, []

    def get_closest_marker(self, name):
        return name == self.marker

    def add_marker(self, mark):
        self.skips.append(mark.kwargs["reason"])


def skipped(port, **options):
    items = {name: Item(name) for name in ("saves", "outputs", "usb")}
    conftest.pytest_collection_modifyitems(config(port, **options), list(items.values()))
    return {name for name, item in items.items() if item.skips}


@pytest.mark.parametrize("port", ["COM5", "/dev/ttyACM0", "alt://COM5", "spy://COM5", "hwgrep://1209:0001",
                                  "socket://192.0.2.1:8732", "socket://box.example:8732", "rfc2217://127.0.0.1:8732"])
def test_a_real_box_saves_and_switches_only_with_the_options(port):
    assert not conftest.is_address(port)
    assert skipped(port) == {"saves", "outputs"}
    assert skipped(port, save=True) == {"outputs"}
    assert skipped(port, switch=True) == {"saves"}


@pytest.mark.parametrize("port", ["socket://127.0.0.1:8732", "socket://[::1]:8732", "socket://localhost:8732"])
def test_the_simulator_runs_everything_but_usb(port):
    assert conftest.is_address(port)
    assert skipped(port) == {"usb"}


def test_an_image_needs_the_option_on_a_real_box():
    with pytest.raises(pytest.UsageError, match="--save-settings"):
        conftest.check_options(config("COM5", image="firmware.bin"))
    conftest.check_options(config("COM5", save=True, image="firmware.bin"))
    conftest.check_options(config("COM5"))
    conftest.check_options(config("socket://127.0.0.1:8732", image="firmware.bin"))


def box(save):
    """The box as `connect` hands it to a test."""
    return conftest.connect.__wrapped__(None, config("loop://", save=save))(identify=False)


@pytest.mark.parametrize("command", [":23#", ":55,0123ABCD#"])
def test_without_the_option_the_box_refuses_to_save(command):
    with box(save=False) as b:
        assert b.ask(":25#") == ":25"  # other commands go out
        for send in (b.ask, lambda c: b.serial.write(b":25#" + c.encode())):
            with pytest.raises(pytest.fail.Exception, match="--save-settings"):
                send(command)
    with box(save=True) as b:
        assert b.ask(command) == command[:-1]

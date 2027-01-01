# SPDX-License-Identifier: GPL-3.0-or-later
"""The rules of conftest.py that keep a real box from saving. Mostly without a box: pyserial's loop:// sends back what it
gets. One test asks the box or the simulator what the guard takes for granted."""
import time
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


# Every form that the firmware takes as a save: frame.cpp drops one space or comma after the number, a ':' starts the
# command again, and session.cpp takes `:23` with nothing left and `:55` with a CRC.
SAVES = [":23#", ":23 #", ":23,#", ":55,0123ABCD#", ":55 0123ABCD#", ":550123ABCD#", ":2:23#", "#noise:23#", ":25#:23 #"]


def sent(b):
    """What went out to the box: loop:// gives it back."""
    return b.serial.read(b.serial.in_waiting)


def splits(command):
    """The command whole, in every two writes, and byte by byte."""
    yield [command]
    for i in range(1, len(command)):
        yield [command[:i], command[i:]]
    yield [command[i:i + 1] for i in range(len(command))]


@pytest.mark.parametrize("command", SAVES)
def test_without_the_option_a_save_is_refused_however_it_is_split(command):
    data = command.encode()
    for parts in splits(data):
        with box(save=False) as b:
            with pytest.raises(pytest.fail.Exception, match="--save-settings"):
                for part in parts:
                    b.serial.write(part)
            out = sent(b)
            assert data.startswith(out) and out != data  # the end of the save stayed here
    with box(save=False) as b:
        with pytest.raises(pytest.fail.Exception, match="--save-settings"):
            b.ask(command)


def test_a_refused_end_is_refused_again():
    with box(save=False) as b:
        b.serial.write(b":23")
        for _ in range(2):  # the box still waits for the end of the command
            with pytest.raises(pytest.fail.Exception, match="--save-settings"):
                b.serial.write(b"#")
        assert sent(b) == b":23"
        assert b.ask(":25#") == ":25"  # a new command starts afresh


def test_other_bytes_after_a_refusal_are_judged_with_what_the_box_has():
    with box(save=False) as b:
        b.serial.write(b":23")
        with pytest.raises(pytest.fail.Exception, match="--save-settings"):
            b.serial.write(b"#")
        b.serial.write(b"x#")  # `:23x#`, which is no save
        assert sent(b) == b":23x#"


def test_a_load_of_the_longest_length_is_refused():
    with box(save=False) as b:
        b.serial.write(b":55" + b"A" * 30)
        b.serial.write(b"A" * 30)  # 62 characters: the most that the box takes
        with pytest.raises(pytest.fail.Exception, match="--save-settings"):
            b.serial.write(b"#")
        b.serial.write(b"A#")  # one more spoils the command
        assert sent(b).endswith(b"AA#")


def test_the_box_drops_an_unfinished_command_when_the_port_opens(connect):
    """A new guard knows nothing of what the one before it held back. `:25#` stands for `:23#`: it stores nothing."""
    with connect(identify=False) as b:
        b.serial.write(b":2")
        assert b.ask("5#") == "OK"  # without a reopen, the two halves are one command
        assert b.ask(":25#:2") == "OK"  # the box has read the start of the next one
    with connect(identify=False) as b:
        b.serial.write(b"5#")
        assert sent_within(b, 0.5) == b""
        assert b.ask(":25#") == "OK"


def sent_within(b, seconds):
    time.sleep(seconds)
    return sent(b)


# Not saves: the firmware answers an error or ignores them.
OTHERS = [b":25#", b":232#", b":23x#", b":23  #", b":23\n#", b":23\xff#", b"23#", b":2#3#", b":23#"[:-1], b":23:25#",
          b":52,box.name,:55#"[:-1], b":52,box.name,x23#", b"\x00\xff#:::##", b":55\t0123ABCD#", b":" + b"5" * 63 + b"#"]


@pytest.mark.parametrize("data", OTHERS)
def test_without_the_option_other_bytes_go_out_unchanged(data):
    for parts in splits(data):
        with box(save=False) as b:
            for part in parts:
                assert b.serial.write(part) == len(part)
            assert sent(b) == data


def test_every_kind_of_data_is_guarded():
    with box(save=False) as b:
        for kind in (bytes, bytearray, memoryview, list):
            b.serial.write(kind(b":25#"))
            assert sent(b) == b":25#"
            with pytest.raises(pytest.fail.Exception, match="--save-settings"):
                b.serial.write(kind(b":23 #"))
        with pytest.raises(pytest.fail.Exception, match="--save-settings"):
            b.serial.writelines([b":2", b"3#"])
        with pytest.raises(TypeError):
            b.serial.write(":25#")  # pyserial takes no text


@pytest.mark.parametrize("command", SAVES)
def test_with_the_option_and_on_the_simulator_a_save_goes_out(command):
    for config_of_box in (config("loop://", save=True), config("socket://127.0.0.1:8732")):
        assert conftest.may_save(config_of_box)
    with box(save=True) as b:
        assert "write" not in vars(b.serial)  # nothing between the test and the port
        for part in command.encode()[:2], command.encode()[2:]:
            b.serial.write(part)
        assert sent(b) == command.encode()

# SPDX-License-Identifier: GPL-3.0-or-later
"""Issue #334: the simulator as a Host sees it."""
import json
import socket
import subprocess
import sys
import time
import zlib

import pytest
import serial
from conftest import FW, NOT_PC_TIME
from upbox import UpBox, UpBoxError

TESTDATA = FW.parent / "sw" / "protocol" / "testdata"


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
        box.do(":23#")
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


def test_the_input_carries_the_loads(start):  # FW-15
    sim = start().hold()

    def reading():
        tag, state, mv, ma, last_trip = box.do(":63#").split(",")
        assert (tag, last_trip) == ("I", "")
        return int(state), int(mv), int(ma)

    with UpBox(sim.address) as box:
        assert reading() == (1, 12000, pytest.approx(1515, abs=1))
        box.do(":61,2,1#")
        assert reading() == (1, 12000, pytest.approx(2315, abs=1))
        box.do(":52,cal.in.gain,10500#")
        assert reading() == (1, 12000, pytest.approx(2431, abs=1))
        sim.act("12v 0")  # USB power
        until(sim, box, "P,3,4,,4,,4,")
        assert reading() == (0, 0, 0)
        assert box.do(":33#").split(",")[3:] == ["40", "0"]  # no 12 V, a setting not saved, and no fault
        sim.act("12v 15700")  # above the limit of the hot-swap controller
        sim.wait(0.2)
        assert reading() == (3, 15700, 0)


def test_the_ambient_sensor_comes_and_goes(start):
    sim = start().hold()
    with UpBox(sim.address) as box:
        assert box.ask(":90#") == "ERR,14"  # none at the start
        sim.act("ambient 4.8 87")
        until(sim, box, "W,2,48,870,28", command=":90#", timeout=50)
        sim.act("ambient -12.5 60.3")
        until(sim, box, "W,2,-125,603,-186", command=":90#", timeout=50)
        sim.act("ambient none")
        # 15 s of the box after the last reading, which is up to 5 s old: well within the 60 s of #340
        assert 8 < until(sim, box, "ERR,14", command=":90#", timeout=50) < 30
        assert box.do(":33#") == "S,1,0,1,0"
        sim.act("ambient 125 0")
        until(sim, box, "W,2,1250,0,-121", command=":90#", timeout=50)
        box.do(":22#")
    with UpBox(sim.address) as box:  # the sensor is outside the box and stays
        until(sim, box, "W,2,1250,0,-121", command=":90#", timeout=50)


def test_the_dew_probes_come_and_go(start):
    sim = start().hold()
    with UpBox(sim.address) as box:
        assert box.do(":65#") == "D,2,0,0,0,0,,0,0,0,0,,0,0"  # none at the start
        sim.act("probe 1 6.4")
        until(sim, box, "D,2,0,0,0,0,64,0,0,0,0,,0,0", command=":65#")
        sim.act("probe 2 -12.5")
        until(sim, box, "D,2,0,0,0,0,64,0,0,0,0,-125,0,0", command=":65#")
        sim.act("probe 1 none")
        until(sim, box, "D,2,0,0,0,0,,0,0,0,0,-125,0,0", command=":65#")
        sim.act("probe 1 -40")
        sim.act("probe 2 125")
        until(sim, box, "D,2,0,0,0,0,-400,0,0,0,0,1250,0,0", command=":65#")
        box.do(":22#")
    with UpBox(sim.address) as box:  # the probes are outside the box and stay
        assert box.do(":65#") == "D,2,0,0,0,0,-400,0,0,0,0,1250,0,0"


def test_dew_channels(start):  # FW-20, FW-03
    sim = start().hold()
    with UpBox(sim.address) as box:
        for command in (":66,1,1,10#", ":66,2,1,50#"):
            assert box.do(command) == "OK"
        until(sim, box, "D,2,1,1,10,1200,,1,1,50,600,,10,50", command=":65#")
        sim.wait(0.3)
        ma = int(box.do(":63#").split(",")[3])
        assert abs(ma - (15 + 1500 + 120 + 300)) <= 25  # the mean of the straps, over 100 ms
        sim.act("dewload 1 900")
        until(sim, box, "D,2,1,1,10,900,,1,1,50,600,,10,50", command=":65#", timeout=5)
        box.do(":22#")
    with UpBox(sim.address) as box:
        until(sim, box, "D,2,1,1,10,900,,1,1,50,600,,10,50", command=":65#")


def test_a_shorted_strap_latches_only_its_channel(start):  # FW-11, FW-12
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":66,1,1,40#")
        box.do(":66,2,1,40#")
        until(sim, box, "D,2,1,1,40,1200,,1,1,40,600,,40,40", command=":65#")
        sim.act("dewshort 1")
        until(sim, box, "D,2,3,0,0,0,,1,1,40,600,,40,40", command=":65#")
        assert box.do(":33#") == "S,1,0,1,10"
        assert box.do(":60#").startswith("P,3,1,1500,")
        assert box.ask(":66,1,1,40#") == "ERR,21"
        box.do(":22#")
    with UpBox(sim.address) as box:
        until(sim, box, "D,2,3,0,0,0,,1,1,40,600,,40,40", command=":65#")
        box.do(":67,1#")
        assert box.do(":65#").startswith("D,2,0,0,0,0,")
        box.do(":66,1,1,40#")
        until(sim, box, "D,2,3,0,0,0,,1,1,40,600,,40,40", command=":65#")  # the short is still there
        sim.act("dewload 1 2500")
        sim.wait(0.1)
        box.do(":67,1#")
        box.do(":66,1,1,40#")
        until(sim, box, "D,2,2,0,0,0,,1,1,40,600,,40,40", command=":65#")


def test_a_strap_that_takes_12_v_down(start):  # FW-10
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":66,1,1,100#")
        sim.wait(1.3)  # 12 V steady for 1 s
        for losses in range(3):
            assert box.do(":33#").endswith(",0"), losses
            sim.act("12v 0", "12v 12000")
            sim.wait(0.1)
            assert box.do(":65#").startswith("D,2,1,1,0,0,") or losses == 2  # it does not heat now
            sim.wait(0.15)  # on again 200 ms after the loss; clean only after 100 ms more
        until(sim, box, "D,2,2,0,0,0,,0,0,0,0,,100,0", command=":65#")
        assert box.do(":60#").startswith("P,3,1,1500,")


def dew_channel(box, n=1):
    """state, mode, duty, mA, probe"""
    return box.do(":65#").split(",")[2:][5 * n - 5:5 * n]


@pytest.mark.parametrize("optic, hours", [("bare", 0.5), ("strap", 0.5), ("lens", 1), ("plate", 1.5)])
def test_automatic_mode_settles(start, optic, hours):  # FW-21, #344
    sim = start().hold()
    with UpBox(sim.address) as box:
        sim.act("ambient 8 93.3", f"optic 1 {optic}")
        until(sim, box, "W,2,80,933,70", command=":90#", timeout=50)
        box.do(":66,1,2#")
        sim.wait(hours * 3600)
        for _ in range(40):
            state, mode, duty, _, probe = dew_channel(box)
            assert (state, mode) == ("1", "2") and 0 <= int(duty) <= 100
            assert abs(int(probe) - 100) <= 10
            sim.wait(25)


def test_automatic_mode_needs_no_host(start):  # FW-24, #344
    sim = start().hold()
    with UpBox(sim.address) as box:
        sim.act("ambient 8 93.3", "optic 1 lens")
        until(sim, box, "W,2,80,933,70", command=":90#", timeout=50)
        box.do(":66,1,2#")
    sim.act("unplug")
    sim.wait(500)
    sim.act("ambient 12 93.3")  # the dew point rises by 3.9 °C while nobody is there
    sim.wait(4000)
    sim.act("replug")
    sim.wait(200)
    with UpBox(sim.address) as box:
        air = box.do(":90#").split(",")
        assert air[:4] == ["W", "2", "120", "933"]
        state, mode, duty, _, probe = dew_channel(box)
        assert (state, mode) == ("1", "2") and int(duty) > 0
        assert abs(int(probe) - int(air[4]) - 30) <= 10


def test_automatic_mode_with_lost_sensors(start):  # FW-22, FW-23, #344
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":52,dew.1.fallback,37#")
        sim.act("ambient 8 93.3")
        sim.act("probe 1 9.5")
        until(sim, box, "W,2,80,933,70", command=":90#", timeout=100)
        box.do(":66,1,2#")
        sim.wait(4)
        assert 9 <= int(dew_channel(box)[2]) <= 13
        sim.act("probe 1 none")
        until(sim, box, "D,2,1,2,70,1200,,0,0,0,0,,0,0", command=":65#", timeout=100)
        sim.act("ambient none")
        assert 50 < until(sim, box, "D,2,1,2,37,1200,,0,0,0,0,,0,0", command=":65#", timeout=200) < 80  # 55 to 61 s


def test_automatic_mode_at_the_start(start, tmp_path):  # FW-03, #344
    file = tmp_path / "eeprom.bin"
    sim = start("--eeprom", file)
    tool(sim, "set", "dew.1.boot", "2", "--save")
    sim.kill()
    sim = start("--eeprom", file).hold()
    sim.act("ambient 8 93.3")
    with UpBox(sim.address) as box:
        until(sim, box, "D,2,1,2,70,1200,,0,0,0,0,,0,0", command=":65#", timeout=50)
        box.do(":22#")
    with UpBox(sim.address) as box:
        until(sim, box, "D,2,1,2,70,1200,,0,0,0,0,,0,0", command=":65#", timeout=4)  # 1 s after 12 V, not 5 s


def test_the_inside_air_and_the_mcu(start):  # SN-15
    sim = start().hold()
    with UpBox(sim.address) as box:
        until(sim, box, "H,350,3300,,,,0,250,400,,,", command=":40#", timeout=50)
        assert box.do(":33#") == "S,1,0,1,0"
        sim.act("mcu 61.7")
        sim.act("inside 50.3 12.5")
        until(sim, box, "H,617,3300,,,,10,503,125,,,", command=":40#", timeout=50)
        assert box.do(":33#") == "S,1,0,101,0"
        box.do(":52,box.warn_temp,510#")
        assert box.do(":40#") == "H,617,3300,,,,0,503,125,,,"
        assert box.do(":33#") == "S,1,0,41,0"  # the setting is not saved
        assert box.do(":63#") == "I,1,12000,1520,"  # 25.3 K warmer copper: 0.31 % more than 1515.5 mA
        box.do(":52,box.warn_temp,500#")
        sim.act("inside none")
        until(sim, box, "H,617,3300,,,,0,,,,,", command=":40#", timeout=50)
        assert box.do(":33#") == "S,1,0,41,0"
        assert box.do(":63#") == "I,1,12000,1515,"
        for _ in range(100):
            box.do(":40#")  # FW-61, with the sensor missing: the time of the box stands still, so it does not wait
        sim.act("inside -12.5 0")
        until(sim, box, "H,617,3300,,,,0,-125,0,,,", command=":40#", timeout=50)


def until(sim, box, wanted, timeout=5, command=":60#"):
    """The answer to `command` becomes `wanted`; returns how many seconds of the box that took."""
    try:
        return sim.until(lambda: box.ask(command) == wanted, timeout)
    except AssertionError as e:
        raise AssertionError(f"{command} {box.ask(command)}, not {wanted}: {e}") from None


def test_an_overload_latches_only_its_output_until_it_is_cleared(start):  # FW-10, FW-12
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":61,2,1#")
        box.do(":61,3,1#")
        sim.wait(0.2)  # the inrush time
        sim.act("load 2 3200")
        until(sim, box, "P,3,1,1500,1,3200,1,300")
        sim.wait(0.5)
        sim.act("load 2 3500")  # above 1.1 times
        assert 1.5 < until(sim, box, "P,3,1,1500,2,0,1,300") < 2.5
        assert box.do(":33#") == "S,1,0,1,2"
        assert box.ask(":61,2,1#") == "ERR,21"
        box.do(":62,2#")
        assert box.do(":60#") == "P,3,1,1500,0,0,1,300"
        assert box.do(":33#") == "S,1,0,1,0"
        box.do(":61,2,1#")
        assert until(sim, box, "P,3,1,1500,2,0,1,300") > 1.5  # it is still there
        box.do(":62,2#")
        sim.act("load 2 5000")  # above 1.5 times
        sim.wait(0.2)
        box.do(":61,2,1#")
        assert until(sim, box, "P,3,1,1500,2,0,1,300") < 0.5
        sim.act("load 2 900")
        box.do(":62,2#")
        box.do(":61,2,1#")
        sim.wait(0.3)
        assert box.do(":60#") == "P,3,1,1500,1,900,1,300"


def test_a_short_latches_only_its_output_and_survives_a_restart(start):  # FW-11, FW-03
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":61,2,1#")
        box.do(":61,3,1#")
        sim.act("short 3")
        assert until(sim, box, "P,3,1,1500,1,800,3,0") < 0.5
        assert box.do(":33#") == "S,1,0,1,4"
        box.do(":22#")
    with UpBox(sim.address) as box:
        assert box.do(":60#") == "P,3,1,1500,1,800,3,0"
        assert box.ask(":61,3,1#") == "ERR,21"
        box.do(":62,3#")
        assert box.do(":60#") == "P,3,1,1500,1,800,0,0"
        box.do(":61,3,1#")
        assert until(sim, box, "P,3,1,1500,1,800,3,0") < 1  # a lasting short
        sim.act("load 3 300")
        box.do(":62,3#")
        box.do(":61,3,1#")  # without waiting: the box itself gives the switch its 100 ms
        sim.wait(0.4)
        assert box.do(":60#") == "P,3,1,1500,1,800,1,300"


def light(box):
    """[set, actual, state] of `:80#`."""
    tag, cover, angle, *values, servo_ma, servo_temp = box.do(":80#").split(",")
    assert (tag, cover, angle, servo_ma, servo_temp) == ("C", "0", "", "", "")
    return [int(v) for v in values]


def test_the_light_and_its_power_cap(start):  # FW-42
    sim = start().hold()
    with UpBox(sim.address) as box:
        assert light(box) == [0, 0, 0]
        assert box.ask(":83,100#") == "ERR,19"
        box.do(":52,fp.fitted,1#")
        idle = int(box.do(":63#").split(",")[3])
        box.do(":83,200#")
        until(sim, box, "C,0,,200,200,1,,", command=":80#", timeout=50)
        assert 18 <= int(box.do(":63#").split(",")[3]) - idle <= 21
        assert box.ask(":83,201#") == "ERR,7"  # above fp.light_max
        box.do(":52,fp.light_max,1500#")
        box.do(":83,1500#")
        sim.wait(8)
        wanted, actual, state = light(box)
        assert (wanted, state) == (1500, 2) and 645 <= actual <= 665  # 0.6 W at 9.1 V
        sim.act("12v 13800")
        sim.wait(5)
        wanted, actual, state = light(box)
        assert (wanted, state) == (1500, 2) and 540 <= actual <= 560  # at 10.9 V
        sim.act("panel 9500")
        until(sim, box, "C,0,,1500,1500,1,,", command=":80#", timeout=50)
        box.do(":22#")
    with UpBox(sim.address) as box:
        assert light(box) == [0, 0, 0]


@pytest.mark.parametrize("fault", ["short", "ground", "none"])
def test_a_faulty_panel_switches_the_light_off(start, fault):  # FW-42
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":52,fp.fitted,1#")
        box.do(":83,100#")
        until(sim, box, "C,0,,100,100,1,,", command=":80#")
        sim.act(f"panel {fault}")
        assert until(sim, box, "C,0,,0,0,3,,", command=":80#") < 0.8
        assert box.do(":33#") == "S,1,0,41,800"
        assert box.ask(":83,100#") == "ERR,21"
        sim.act("panel 2500")
        box.do(":86#")
        assert box.do(":33#") == "S,1,0,41,0"
        sim.wait(0.5)
        assert light(box) == [0, 0, 0]
        box.do(":83,100#")
        until(sim, box, "C,0,,100,100,1,,", command=":80#")
        sim.act("12v 0")
        until(sim, box, "C,0,,0,0,0,,", command=":80#")
        sim.act("12v 12000")
        sim.wait(0.5)
        assert light(box) == [0, 0, 0]


def servo(box):
    """[state, sent, answered, status] of `:87#`."""
    tag, *values = box.do(":87#").split(",")
    assert tag == "V" and len(values) == 4
    return values


def servo_ends(sim, box):
    """Waits for the end of a test of the servo."""
    sim.until(lambda: servo(box)[0] != "1", timeout=30)
    return servo(box)


@pytest.mark.parametrize("line", ["servo ok", "servo noise"])
def test_the_servo_answers(start, line):  # FW-43
    sim = start().hold()
    sim.act(line)
    with UpBox(sim.address) as box:
        assert servo(box) == ["0", "0", "0", ""]
        assert box.ask(":87,1#") == "ERR,19"  # fp.fitted = 0
        box.do(":52,fp.fitted,1#")
        idle = int(box.do(":63#").split(",")[3])
        box.do(":87,1000#")
        sim.wait(0.5)
        assert 29 <= int(box.do(":63#").split(",")[3]) - idle <= 31  # it has its supply
        assert servo_ends(sim, box) == ["2", "1000", "1000", "0"]
        sim.wait(0.2)
        assert int(box.do(":63#").split(",")[3]) == idle
        assert box.do(":33#") == "S,1,0,41,0"
        sim.act("servo status 32")
        box.do(":87,1#")
        assert servo_ends(sim, box) == ["2", "1", "1", "20"]
        assert box.do(":33#") == "S,1,0,41,20000"
        box.do(":86#")
        assert box.do(":33#") == "S,1,0,41,0"


@pytest.mark.parametrize("line", ["servo none", "servo broken"])
def test_a_servo_that_does_not_answer(start, line):  # FW-43
    sim = start().hold()
    sim.act(line)
    with UpBox(sim.address) as box:
        box.do(":52,fp.fitted,1#")
        for _ in range(2):
            box.do(":87,1000#")
            assert servo_ends(sim, box)[:3] == ["3", "3", "0"]
            assert box.do(":33#") == "S,1,0,41,20000"
            assert box.ask(":87,1#") == "ERR,21"
            sim.wait(10)
            assert servo(box)[:3] == ["3", "3", "0"]
            sim.act("12v 0", "wait 2000", "12v 12000")
            sim.wait(2)
            assert box.ask(":87,1#") == "ERR,21"  # only `:86#` or a restart allows new tries
            box.do(":86#")
        sim.act("servo ok")
        box.do(":87,5#")
        assert servo_ends(sim, box) == ["2", "5", "5", "0"]


def drivers(box):
    """[hottest, warnings, driver 1, driver 2, driver 3] of `:40#`."""
    fields = box.do(":40#").split(",")
    return [fields[5], fields[6], *fields[9:]]


def test_the_motor_drivers(start):  # ST-13, FW-38
    sim = start().hold()
    with UpBox(sim.address) as box:
        assert drivers(box) == ["", "0", "", "", ""]
        box.do(":52,mot.1.fitted,1#")
        box.do(":52,mot.2.fitted,1#")
        assert 1 < sim.until(lambda: drivers(box) == ["0", "0", "0", "0", ""]) < 1.5  # the supply stays off for 1 s
        sim.act("driver 2 noise", "driver 1 120")
        sim.wait(0.5)
        assert drivers(box) == ["120", "2", "120", "0", ""]
        assert box.do(":33#") == "S,1,0,141,0"
        sim.act("driver 1 ok", "driver 2 ok", "driver 2 reset")
        sim.wait(0.5)
        assert drivers(box) == ["0", "4", "0", "0", ""]
        box.do(":76,1#")
        assert drivers(box) == ["0", "0", "0", "0", ""]
        assert box.ask(":76,2#") == "ERR,19"


def test_a_motor_driver_that_does_not_answer(start):
    sim = start().hold()
    sim.act("driver 1 none")
    with UpBox(sim.address) as box:
        box.do(":52,mot.1.fitted,1#")
        box.do(":52,mot.2.fitted,1#")
        assert sim.until(lambda: box.do(":33#") == "S,1,5,41,4000") < 1.7
        assert drivers(box) == ["0", "0", "", "0", ""]
        sim.act("driver 1 ok")
        sim.wait(2)
        assert box.do(":33#") == "S,1,5,41,4000"
        box.do(":76,1#")
        box.do(":34,0#")
        sim.wait(1.7)
        assert box.do(":33#") == "S,1,0,41,0" and drivers(box) == ["0", "0", "0", "0", ""]


def test_a_short_of_the_motor_supply(start):  # FW-38
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":52,mot.1.fitted,1#")
        sim.wait(2)
        sim.act("motorsupply short")
        assert sim.until(lambda: box.do(":33#") == "S,1,0,41,100") < 0.5
        sim.act("motorsupply ok")
        sim.wait(60)
        assert box.do(":33#") == "S,1,0,41,100" and drivers(box) == ["", "0", "", "", ""]
        box.do(":76,1#")
        sim.wait(2)
        assert box.do(":33#") == "S,1,0,41,0" and drivers(box) == ["0", "0", "0", "", ""]


def test_a_motor_that_feeds_current_back(start):  # FW-38, #548
    sim = start().hold()
    with UpBox(sim.address) as box:
        for command in ("fitted,1", "max,1000000", "speed,20000", "accel,20000"):
            box.do(f":52,mot.1.{command}#")
        sim.wait(2)
        sim.act("motorsupply feedback")
        box.do(":74,1,0#")
        box.do(":71,1,900000#")
        assert sim.until(lambda: box.do(":33#") == "S,1,0,41,40100") < 5
        assert box.ask(":71,1,0#") == "ERR,21"
        box.do(":76,1#")
        assert box.do(":33#") == "S,1,0,41,0" and box.ask(":71,1,0#") == "ERR,17"
        box.do(":52,mot.1.mode,1#")
        sim.wait(2)
        box.do(":74,1,0#")
        box.do(":71,1,60000#")
        assert sim.until(lambda: box.do(":33#").startswith("S,1,")) < 6
        assert box.do(":33#") == "S,1,0,41,0" and box.do(":70,1#").startswith("M,1,60000,")


@pytest.mark.parametrize("saving", [False, True])
def test_a_short_of_the_motor_supply_is_no_fault_of_a_driver(start, saving):  # FW-38
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":52,mot.1.fitted,1#")
        box.do(":52,mot.2.fitted,1#")
        for at in range(200):  # the drivers are looked at every 200 ms
            sim.wait(1.7 + at / 1000)
            if saving:
                box.serial.write(b":23#")
                sim.sync()
            sim.act("motorsupply short")
            sim.wait(2)
            if saving:
                assert box.read_answer() == "OK"
            assert box.do(":33#") == f"S,1,0,{1 if saving else 41},100", f"{at} ms"
            sim.act("motorsupply ok")
            box.do(":76,1#")


def test_a_silent_motor_driver_is_reported_while_saves_run(start):
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":52,mot.1.fitted,1#")
        sim.wait(2)
        sim.act("driver 1 none")
        box.serial.write(b":23#" * 20 + b":33#")
        for _ in range(500):  # the box looks for the next command between two lines
            sim.wait(0.01)
        assert [box.read_answer() for _ in range(20)] == ["OK"] * 20
        assert box.read_answer() == "S,1,5,1,4000"


def test_only_losses_in_a_row_latch_the_motor_supply(start):  # FW-38
    sim = start().hold()
    dip = "12v 0", "wait 200", "12v 12000", "wait 500"
    with UpBox(sim.address) as box:
        box.do(":52,mot.1.fitted,1#")
        sim.wait(10)
        sim.act(*dip * 3)  # the first ends a supply that was on for long
        sim.wait(600)
        box.do(":52,mot.1.fitted,0#")
        sim.wait(60)
        box.do(":52,mot.1.fitted,1#")
        sim.wait(0.5)
        sim.act(*dip * 2)
        assert box.do(":33#") == "S,1,0,41,0"
        sim.act(*dip)
        assert box.do(":33#") == "S,1,0,41,100"


@pytest.mark.parametrize("ms", [5, 50, 200, 2000])
def test_a_loss_of_12_v_is_no_fault_of_the_motors(start, ms):
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":52,mot.1.fitted,1#")
        sim.wait(2)
        sim.act("12v 0", f"wait {ms}", "12v 12000")
        sim.wait(2)
        assert box.do(":33#") == "S,1,0,41,0" and drivers(box)[2] == "0"


def motor(box, channel=1):
    """[state, position, target, flags] of `:70`."""
    return box.do(f":70,{channel}#").split(",")[1:]


def with_motors(sim, box):
    for channel in (1, 2):
        box.do(f":52,mot.{channel}.fitted,1#")
    sim.wait(2)
    for channel in (1, 2):
        box.do(f":74,{channel},5000#")


def test_a_motor_moves(start):  # FW-30, FW-32, FW-35
    sim = start().hold()
    with UpBox(sim.address) as box:
        assert int(box.identity["caps"], 16) & 2
        assert motor(box) == ["0", "0", "", "1"]
        assert box.ask(":71,1,5#") == box.ask(":74,1,5#") == "ERR,19"
        box.do(":52,mot.1.fitted,1#")
        sim.wait(2)
        assert box.ask(":71,1,5#") == "ERR,17"
        with_motors(sim, box)
        assert motor(box) == ["1", "5000", "", "0"]
        assert box.ask(":71,1,10001#") == box.ask(":72,1,-5001#") == "ERR,7"
        box.do(":71,1,7000#")
        sim.wait(1)
        state, position, target, flags = motor(box)
        assert (state, target, flags) == ("2", "7000", "4") and 5000 < int(position) < 7000
        assert box.do(":33#").startswith("S,2,")
        for command in (":71,2,1#", ":72,2,1#", ":52,mot.1.speed,5#", ":22#", ":31#", ":24#", ":74,1,5#"):
            assert box.ask(command) == "ERR,8", command
        assert sim.until(lambda: motor(box)[0] == "1") < 3
        assert motor(box) == ["1", "7000", "", "4"] and box.do(":33#").startswith("S,1,")
        box.do(":72,2,-3000#")
        sim.wait(1.5)
        box.do(":30#")
        assert motor(box, 2)[0] == "4"
        assert sim.until(lambda: motor(box, 2)[0] == "1") < 1
        assert 2000 < int(motor(box, 2)[1]) < 5000 and motor(box, 2)[3] == "4"
        box.do(":71,2,5000#")
        sim.wait(5)
        assert motor(box, 2) == ["1", "5000", "", "4"]


def test_a_motor_goes_on_when_the_host_closes(start):  # decision 5 of #348
    sim = start().hold()
    with UpBox(sim.address) as box:
        with_motors(sim, box)
        box.do(":71,1,9000#")
        sim.wait(1)
    sim.sync()
    sim.wait(1)
    with UpBox(sim.address) as box:
        assert motor(box)[0] == "2"
        sim.wait(5)
        assert motor(box) == ["1", "9000", "", "4"]


@pytest.mark.parametrize("ms", [1, 3, 20, 200, 2000])
def test_a_loss_of_12_v_ends_a_move(start, ms):  # FW-34
    sim = start().hold()
    with UpBox(sim.address) as box:
        with_motors(sim, box)
        box.do(":71,1,9000#")
        sim.wait(1.2)
        sim.act("12v 0", f"wait {ms}", "12v 12000")
        sim.wait(1.5)
        state, position, target, flags = motor(box)
        assert (state, target) == ("1", "") and int(flags, 16) & 1 and 5000 < int(position) < 9000
        assert motor(box, 2)[:3] == ["1", "5000", ""] and int(motor(box, 2)[3], 16) & 1 == 0
        sim.wait(5)
        assert motor(box)[1] == position
        assert box.ask(":71,1,5000#") == "ERR,17"
        box.do(":72,1,100#")
        sim.wait(3)
        assert motor(box)[:2] == ["1", str(int(position) + 100)]
        box.do(":74,1,5000#")
        box.do(":71,1,5100#")
        sim.wait(3)
        assert motor(box) == ["1", "5100", "", "4"]


@pytest.mark.parametrize("ms, trusted", [(0, True), (2, False), (50, False), (1000, False), (4000, True)])
def test_a_power_cut_and_the_position(start, tmp_path, ms, trusted):  # FW-34, FW-54, #349
    """The program is killed, so only what is in the EEPROM is left. The move takes about 2.5 s."""
    memory = "--eeprom", tmp_path / "box.bin"
    sim = start(*memory).hold()
    with UpBox(sim.address) as box:
        with_motors(sim, box)
        sim.act("hold off")  # a save needs time
        box.do(":23#")
        sim.hold()
        sim.wait(0.5)
        if ms:
            box.do(":71,1,7000#")
            sim.wait(ms / 1000)
        sim.kill()
    sim = start(*memory).hold()
    with UpBox(sim.address) as box:
        sim.wait(2)
        assert motor(box) == ["1", "7000" if ms == 4000 else "5000", "", "0" if trusted else "1"]
        assert motor(box, 2) == ["1", "5000", "", "0"]
        if not trusted:
            assert box.ask(":71,1,5100#") == "ERR,17"
            box.do(":74,1,5000#")
        box.do(":71,1,5100#")
        sim.wait(5)
        assert motor(box) == ["1", "5100", "", "4"]
        sim.kill()
    with UpBox(start(*memory).address) as box:
        assert motor(box)[1] == "5100" and motor(box)[3] == "0"


def with_a_home_switch(sim, box, kind=1, steps=-100):
    """Stepper Channel 1 stands at 5000 and is trusted. The switch is `steps` full steps of 16 away."""
    sim.act(f"home 1 {'closes' if kind == 1 else 'opens'} {steps}")
    box.do(f":52,mot.1.home,{kind}#")
    with_motors(sim, box)


@pytest.mark.parametrize("kind", [1, 2])
def test_a_motor_homes(start, kind):  # FW-36, #288
    sim = start().hold()
    with UpBox(sim.address) as box:
        with_motors(sim, box)
        assert box.ask(":75,1#") == "ERR,12"
        with_a_home_switch(sim, box, kind)
        box.do(":52,mot.1.home_pos,200#")
        sim.wait(0.1)
        assert box.ask(":71,1,300#") == "ERR,17"
        box.do(":75,1#")
        sim.wait(1)
        state, position, target, flags = motor(box)
        assert (state, target, flags) == ("3", "200", "5") and int(position) < 5000
        assert box.ask(":75,1#") == box.ask(":71,2,1#") == "ERR,8"
        assert sim.until(lambda: motor(box)[0] == "1", timeout=20) > 2
        assert motor(box) == ["1", "200", "", "6"] and box.do(":34#") == "E,0"
        assert box.ask(":71,1,199#") == "ERR,7"  # the travel ends at the switch
        for target, flags in (3000, "4"), (200, "6"):
            box.do(f":71,1,{target}#")
            sim.until(lambda: motor(box)[0] == "1", timeout=10)
            assert motor(box) == ["1", str(target), "", flags]


def test_a_motor_with_a_wrong_position_homes_at_the_switch(start):  # FW-36, #288
    sim = start().hold()
    with UpBox(sim.address) as box:
        with_a_home_switch(sim, box)  # it is at 3400, not at 0
        box.do(":71,1,1000#")
        sim.until(lambda: motor(box)[0] == "3", timeout=10)
        sim.until(lambda: motor(box)[0] == "1", timeout=20)
        assert motor(box) == ["1", "0", "", "6"] and box.do(":34#") == "E,0"


@pytest.mark.parametrize("kind", [1, 2])
def test_homing_without_the_cable(start, kind):  # FW-36, #288
    sim = start().hold()
    with UpBox(sim.address) as box:
        with_a_home_switch(sim, box, kind)
        sim.act("home 1 off")
        box.do(":75,1#")
        assert sim.until(lambda: motor(box)[0] == "1", timeout=30) > 1
        assert int(motor(box)[3], 16) & 1 and box.do(":34#") == "E,1"
        assert box.ask(":71,1,5000#") == "ERR,17"


def test_a_power_cut_in_a_homing(start, tmp_path):  # FW-34, FW-36, #288
    memory = "--eeprom", tmp_path / "box.bin"
    sim = start(*memory).hold()
    with UpBox(sim.address) as box:
        with_a_home_switch(sim, box)
        sim.act("hold off")
        box.do(":23#")
        sim.hold()
        box.do(":75,1#")
        sim.wait(2)
        sim.kill()
    with UpBox(start(*memory).hold().address) as box:
        assert motor(box)[1] == "5000" and int(motor(box)[3], 16) & 1


def test_a_restart_waits_until_the_position_is_stored(start):  # #349
    sim = start().hold()
    with UpBox(sim.address) as box:
        with_motors(sim, box)
        sim.act("hold off")  # a save needs time
        box.do(":23#")
        sim.hold()
        box.do(":71,1,5010#")
        sim.until(lambda: motor(box)[0] == "1")
        assert box.ask(":22#") == box.ask(":31#") == "ERR,8"
        sim.wait(0.4)
        box.do(":22#")
        sim.wait(2)
    with UpBox(sim.address) as box:
        assert motor(box) == ["1", "5010", "", "0"]


def test_no_move_without_the_eeprom(start):  # #349
    sim = start().hold()
    with UpBox(sim.address) as box:
        with_motors(sim, box)
        sim.wait(0.1)
        sim.act("eeprom silent")
        box.do(":71,1,6000#")
        sim.wait(1)
        assert motor(box) == ["1", "5000", "", "0"]
        assert box.do(":33#").split(",")[2] == "4"
        sim.act("eeprom ok")
        box.do(":34,0#")
        box.do(":71,1,6000#")
        sim.wait(5)
        assert motor(box) == ["1", "6000", "", "4"] and box.do(":33#").split(",")[2] == "0"


def test_a_move_with_backlash_is_one_move(start):  # FW-32, PROFILES: `mot.n.backlash`
    sim = start().hold()
    with UpBox(sim.address) as box:
        with_motors(sim, box)
        box.do(":52,mot.1.backlash,500#")
        box.do(":71,1,4000#")
        seen = [5000]
        while (now := motor(box))[0] == "2":
            assert now[2] == "4000"
            seen.append(int(now[1]))
            sim.wait(0.01)
            assert len(seen) < 1000
        assert min(seen) == 3500 and now == ["1", "4000", "", "4"]
        turn = seen.index(3500)
        assert seen[:turn] == sorted(seen[:turn], reverse=True) and seen[turn:] == sorted(seen[turn:])
        box.do(":30#")
        sim.wait(1)
        box.do(":71,1,3000#")  # and a halt in the first part leaves out the second one
        sim.until(lambda: int(motor(box)[1]) < 3500)
        box.do(":73,1#")
        sim.wait(3)
        state, position, target, flags = motor(box)
        assert (state, target, flags) == ("1", "", "4") and 2500 < int(position) < 3500


@pytest.mark.parametrize("seconds, back", [(1, False), (2.7, True)])
def test_a_loss_of_12_v_in_a_move_with_backlash(start, seconds, back):  # FW-34
    sim = start().hold()
    with UpBox(sim.address) as box:
        with_motors(sim, box)
        box.do(":52,mot.1.backlash,500#")
        box.do(":71,1,4000#")
        sim.wait(seconds)
        before = int(motor(box)[1])
        sim.wait(0.02)
        assert (int(motor(box)[1]) > before) == back  # the second part
        sim.act("12v 0", "wait 5", "12v 12000")
        sim.wait(1.5)
        state, stands, target, flags = motor(box)
        assert (state, target) == ("1", "") and int(flags, 16) & 1 and 3500 < int(stands) != 4000
        sim.wait(3)
        assert motor(box)[1] == stands


def test_a_motor_that_rests(start):  # PROFILES: `mot.n.idle_off`, PROTOCOL, "Coils"
    sim = start().hold()
    with UpBox(sim.address) as box:
        with_motors(sim, box)
        box.do(":52,mot.1.idle_off,2#")
        box.do(":71,1,5100#")
        sim.until(lambda: motor(box)[0] == "1")
        assert 1.9 < sim.until(lambda: motor(box)[3] == "0") < 2.3
        for command in (":52,mot.1.idle_off,0#", ":52,mot.1.hold_ma,300#", ":76,1#"):  # no setting switches them on
            box.do(command)
            sim.wait(0.5)
            assert motor(box) == ["1", "5100", "", "0"], command
        box.do(":71,1,5000#")
        sim.wait(3)
        assert motor(box) == ["1", "5000", "", "4"]
        box.do(":52,mot.1.hold_ma,33#")
        sim.wait(0.5)
        assert motor(box)[3] == "0"
        box.do(":52,mot.1.hold_ma,240#")
        sim.act("12v 0", "wait 20", "12v 12000")
        sim.wait(1.5)
        assert motor(box) == ["1", "5000", "", "0"]


def test_a_move_that_would_heat_too_much(start):  # FW-33
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":52,mot.1.run_ma,1100#")
        box.do(":52,mot.1.max,1000000#")
        with_motors(sim, box)
        sim.wait(2240)  # after a start the box counts as warm
        assert box.ask(":72,1,179511#") == "ERR,23"  # 180.011 s
        box.do(":72,1,179500#")  # 180 s
        sim.wait(175)
        assert motor(box)[0] == "2"
        sim.wait(6)
        assert motor(box) == ["1", "184500", "", "4"]


def test_moves_rest_by_their_heat(start):  # ST-14, FW-33
    sim = start().hold()
    with UpBox(sim.address) as box:
        for channel in (1, 2):
            box.do(f":52,mot.{channel}.max,1000000#")
            box.do(f":52,mot.{channel}.run_ma,1100#")
        with_motors(sim, box)

        def wait_for(move):
            return sim.until(lambda: box.ask(move) == "OK", timeout=3000) / 60

        assert 36 < wait_for(":71,1,184500#") < 40  # 3 minutes: after a start the box counts as warm
        sim.wait(182)
        assert motor(box)[1] == "184500"
        assert box.ask(":71,1,5000#") == box.ask(":72,2,1000#") == "ERR,23"  # the other motor too
        box.do(":52,mot.2.run_ma,400#")
        box.do(":72,2,1000#")  # never refused for the moves before it
        sim.wait(3)
        assert 36 < wait_for(":71,1,5000#") < 40
        box.do(":30#")
        sim.wait(300)
        for i in range(10):
            box.do(f":72,1,{1500 if i % 2 else -1500}#")
            sim.wait(3)
        assert box.ask(":22#") == "OK"
    with UpBox(sim.address) as box:
        box.do(":32#")
        box.do(":52,mot.1.run_ma,1100#")
        with_motors(sim, box)
        assert box.ask(":72,1,1000#") == "ERR,23"


def test_a_silent_motor_driver_shows_again_after_a_clear(start):  # PROTOCOL, "Motor drivers"
    sim = start().hold()
    with UpBox(sim.address) as box:
        with_motors(sim, box)
        took = []
        for i in range(10):
            box.do(":72,1,20#")  # with current it takes the longest
            sim.wait(1 + 0.037 * i)
            sim.act("driver 1 none")
            sim.until(lambda: box.do(":33#").endswith(",4000"))
            assert box.ask(":71,1,5#") == "ERR,21"
            box.do(":76,1#")
            assert not box.do(":33#").endswith(",4000")
            took.append(sim.until(lambda: box.do(":33#").endswith(",4000")))
            sim.act("driver 1 ok")
            box.do(":76,1#")
            sim.wait(1.7)
        assert 1.0 < max(took) < 1.7, took


def test_a_short_of_the_flat_panel_supply(start):  # FW-38
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":52,fp.fitted,1#")
        sim.act("servo short")  # `servo ok` plugs a servo in, and ends the short
        box.do(":87,5#")
        assert sim.until(lambda: box.do(":33#") == "S,1,0,41,400") < 0.5
        assert servo(box)[0] == "4"
        assert box.ask(":87,1#") == box.ask(":83,10#") == "ERR,21"
        sim.act("servo ok")
        box.do(":86#")
        box.do(":83,100#")
        until(sim, box, "C,0,,100,100,1,,", command=":80#")
        box.do(":87,5#")
        assert servo_ends(sim, box) == ["2", "5", "5", "0"]
        assert light(box) == [100, 100, 1]


def test_12_v_goes_away_during_a_test_of_the_servo(start):  # FW-43
    sim = start().hold()
    sim.act("servo ok")
    with UpBox(sim.address) as box:
        box.do(":52,fp.fitted,1#")
        for i, ms in enumerate((2, 5, 40, 90, 200, 2000)):
            box.do(":87,1000#")
            sim.wait(1.5 + 0.017 * i)
            assert servo(box)[0] == "1"
            sim.act("12v 0", f"wait {ms}", "12v 12000")
            sim.wait(1)
            assert servo(box)[0] == "4" and box.do(":33#") == "S,1,0,41,0"


def test_the_light_when_12_v_moves(start):  # FW-42, #357
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":52,fp.fitted,1#")
        for i in range(8):  # at another moment between two measurements of the input each time
            box.do(":83,100#")
            until(sim, box, "C,0,,100,100,1,,", command=":80#")
            sim.wait(0.013 * i)
            sim.act("12v 0")
            until(sim, box, "C,0,,0,0,0,,", command=":80#")
            assert box.do(":33#").split(",")[4] == "0"
            sim.act("12v 12000")
            until(sim, box, "S,1,0,41,0", command=":33#")
        ms = ["12v 14500"] * 150 + ["12v 12000"] * 50 + ["12v 14500"]  # each line acts for 1 ms
        for i in range(4):
            box.do(":83,0#")  # forgets the jumps before: five of them switch it off
            box.do(":83,100#")
            until(sim, box, "C,0,,100,100,1,,", command=":80#")
            sim.wait(0.023 * i)
            sim.act(*ms)
            sim.wait(1)
            assert light(box) == [100, 100, 1]
            sim.act("12v 12000")
            sim.wait(0.1)


def fan(box):
    """[state, duty, rpm] of `:88#`; rpm is None while it is not known."""
    tag, *values = box.do(":88#").split(",")
    assert tag == "A"
    return [int(v) if v else None for v in values]


def until_fan(sim, box, state):
    sim.until(lambda: fan(box)[0] == state, timeout=400)


def input_ma(box):
    return int(box.do(":63#").split(",")[3])


def test_the_fan_follows_the_temperature(start):  # FW-44, FN-08
    sim = start().hold()
    with UpBox(sim.address) as box:
        idle = input_ma(box)
        sim.act("mcu 60")
        sim.wait(10)
        assert fan(box) == [0, 0, 0]
        assert input_ma(box) == idle  # nothing draws current from the Fan Output
        sim.act("mcu 44")
        sim.wait(4)
        box.do(":52,fan.fitted,1#")
        until_fan(sim, box, 2)
        sim.wait(30)
        state, duty, rpm = fan(box)
        assert (state, duty) == (2, 60) and 1800 <= rpm <= 1950
        assert input_ma(box) >= idle + 50
        sim.act("mcu 50")
        sim.wait(30)
        state, duty, rpm = fan(box)
        assert (state, duty) == (2, 100) and 2970 <= rpm <= 3060
        sim.act("12v 0")
        until_fan(sim, box, 1)
        assert fan(box) == [1, 0, 0]
        sim.act("12v 12000")
        until_fan(sim, box, 2)
        sim.act("mcu 37.9")
        until_fan(sim, box, 1)
        assert box.do(":33#") == "S,1,0,41,0"


def test_a_fan_that_stops_and_starts_again(start):  # FN-08
    sim = start().hold()
    with UpBox(sim.address) as box:
        sim.act("mcu 50")
        box.do(":52,fan.fitted,1#")
        until_fan(sim, box, 2)
        sim.wait(10)
        sim.act("fan stall")
        until_fan(sim, box, 3)
        assert box.do(":33#") == "S,1,0,41,1000"
        until_fan(sim, box, 2)
        assert box.do(":33#") == "S,1,0,41,0"


def dropout(sim, ms):
    sim.act("12v 0", f"wait {ms - 1}", "12v 12000")  # each line acts for 1 ms, unless it says more


def test_dropouts_of_12_v_are_no_stall(start):  # FN-08; each gave a false stall on the bench
    sim = start().hold()
    with UpBox(sim.address) as box:
        def poll(what, timeout):
            """Until `what(state, duty, rpm)`, with a look every 0.1 s: a state in between counts too."""
            end = sim.act() + timeout * 1000
            while not what(*(now := fan(box))):
                assert sim.wait(0.1) < end, now

        def turns(state, _, rpm):
            assert state in (1, 2) and box.do(":33#").split(",")[4] == "0"
            return state == 2 and rpm is not None and rpm >= 2500

        sim.act("mcu 50")
        box.do(":52,fan.fitted,1#")
        poll(turns, 400)
        for ms in (5, 20, 50, 100, 300, 5, 50, 300, 1000, 2000):
            dropout(sim, ms)
            poll(lambda state, duty, rpm: (rpm or 0) < 2000, 100)  # the dropout has shown
            poll(turns, 400)
        sim.act("fan blocked")
        until_fan(sim, box, 3)
        duties = []
        poll(lambda state, duty, rpm: duties.append(duty) or state == 4, 400)
        assert sum(a == 0 and b == 100 for a, b in zip([0] + duties, duties)) == 3  # no dropout used one


@pytest.mark.parametrize("ms", [50, 1000])
def test_a_dropout_at_the_lowest_duty(start, ms):  # FN-08
    sim = start().hold()
    with UpBox(sim.address) as box:
        sim.act("mcu 40")
        box.do(":52,fan.fitted,1#")
        sim.wait(15)
        assert fan(box)[:2] == [2, 20]
        dropout(sim, ms)
        sim.wait(5)  # the fan turns since 0.5 to 1 s
        assert fan(box)[:2] == [2, 100]
        sim.wait(10)
        state, duty, rpm = fan(box)
        assert (state, duty) == (2, 20) and rpm >= 600


@pytest.mark.parametrize("trouble, duty", [("blocked", 100), ("short", 0)])
def test_a_fan_that_fails_to_start(start, trouble, duty):  # FN-08
    sim = start().hold()
    with UpBox(sim.address) as box:
        sim.act("mcu 50")
        sim.act(f"fan {trouble}")
        box.do(":52,fan.fitted,1#")
        until_fan(sim, box, 3)
        until_fan(sim, box, 4)
        assert fan(box) == [4, duty, 0]
        assert box.do(":33#") == "S,1,0,41,1000"
        sim.act("fan ok")
        sim.wait(20)
        assert fan(box)[0] == 4
        box.do(":89#")
        until_fan(sim, box, 2)
        assert box.do(":33#") == "S,1,0,41,0"


BLINK, FAST = (100, 2000), (200, 400)  # ms lit, and from one to the next


def watch(sim, seconds):
    """What each LED does in the next `seconds` of the box: "off", "on", or its blink as (ms lit, period)."""
    sim.leds.clear()
    begin = sim.act("leds")
    end = sim.wait(seconds)
    sim.act("leds off")
    result = []
    for color in (1, 2):
        states = [(change[0], change[color]) for change in sim.leds]
        edges = [states[0]] + [b for a, b in zip(states, states[1:]) if a[1] != b[1]]
        if len(edges) == 1:
            result.append("on" if edges[0][1] else "off")
            continue
        on = [ms for ms, lit in edges[1:] if lit]
        lit = {after - ms for (ms, state), (after, _) in zip(edges[1:], edges[2:]) if state}
        periods = {b - a for a, b in zip(on, on[1:])}
        assert len(lit) == len(periods) == 1, f"irregular from {begin} to {end}: {edges}"
        result.append((lit.pop(), periods.pop()))
    return tuple(result)


def test_the_leds_tell_the_state(start):  # FW-45: each row of the table, from the last but one to the first and back
    sim = start().hold()
    sim.wait(1)
    assert watch(sim, 7) == (BLINK, "off")
    with UpBox(sim.address) as box:
        sim.wait(0.01)
        assert watch(sim, 7) == ("on", "off")
        sim.act("12v 0")
        sim.wait(0.2)
        assert watch(sim, 7) == ("off", BLINK)
        sim.act("12v 12000", "load 2 8000")
        sim.wait(1)
        assert watch(sim, 7) == ("on", "off")
        box.do(":61,2,1#")
        until(sim, box, "P,3,1,1500,2,0,0,0")
        sim.wait(0.01)
        assert watch(sim, 7) == ("off", "on")
        sim.act("12v 0")
        sim.wait(0.2)
        assert watch(sim, 7) == ("off", "on")  # the lower row wins
        sim.act("12v 12000")
        sim.wait(1)
        box.do(":62,2#")
        sim.wait(0.01)
        assert watch(sim, 7) == ("on", "off")
    sim.sync()
    sim.wait(0.01)
    assert watch(sim, 7) == (BLINK, "off")


def test_the_leds_when_the_cable_goes(start):  # FW-45
    sim = start().hold()
    with UpBox(sim.address):
        sim.wait(0.01)
        assert watch(sim, 7) == ("on", "off")
        sim.act("unplug")
        sim.sync()
        sim.wait(0.01)
        assert watch(sim, 7) == (BLINK, "off")


def test_damaged_settings_blink_fast_until_a_save(start):  # FW-45, FW-58
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":52,led.on,0#")
        sim.wait(0.01)
        assert watch(sim, 7) == ("off", "off")
        sim.act("eeprom both bad", "powercut")
    sim.wait(1)
    assert watch(sim, 7) == ("off", FAST)
    with UpBox(sim.address) as box:
        assert int(box.do(":33#").split(",")[3], 16) & 1 << 4
        box.do(":52,led.on,0#")
        sim.wait(0.01)
        assert watch(sim, 7) == ("off", FAST)  # also at a dark site
        sim.act("hold off")
        box.do(":23#")
        sim.hold()
        sim.wait(0.01)
        assert watch(sim, 7) == ("off", "off")


def test_a_dark_site_still_shows_a_fault(start):  # FW-45
    sim = start().hold()
    with UpBox(sim.address) as box:
        box.do(":52,led.on,0#")
        sim.act("12v 0")
        sim.wait(0.2)
        assert watch(sim, 7) == ("off", "off")
        sim.act("12v 12000", "short 2")
        sim.wait(1)
        box.do(":61,2,1#")
        until(sim, box, "P,3,1,1500,3,0,0,0")
        sim.wait(0.01)
        assert watch(sim, 7) == ("off", "on")


@pytest.mark.parametrize("ms", [5, 100, 1000, 1890])
def test_a_short_loss_of_12_v_shows_no_red(start, ms):  # FW-45
    sim = start().hold()
    with UpBox(sim.address):
        sim.wait(1)
        sim.act("leds")
        dropout(sim, ms)
        sim.wait(3)
        assert not any(red for _, _, red in sim.leds)
        assert sim.leds[-1][1:] == (1, 0)


def test_wrong_lines_change_nothing(start):
    sim = start().hold()
    with UpBox(sim.address) as box:
        for line in ("", "load", "load 1", "load 0 100", "load 4 100", "load 1 -1", "load 1 50001", "load 1 100 2",
                     "short", "short 0", "short 4", "short 1 2", "shorted 1",
                     "ambient", "ambient 20", "ambient off", "ambient 126 50", "ambient 20 101", "ambient 20 50 1",
                     "probe", "probe 1", "probe 0 20", "probe 5 20", "probe 1 -41", "probe 1 126", "probe 1 off",
                     "dewload", "dewload 1", "dewload 0 100", "dewload 3 100", "dewload 1 50001", "dewshort", "dewshort 3",
                     "optic", "optic 1", "optic 1 moon", "optic 0 bare", "optic 3 bare", "optic 1 bare 2",
                     "fan", "fan off", "fan ok 1",
                     "home", "home 1", "home 0 off", "home 3 on", "home 1 closes", "home 1 opens 0", "home 1 closes 1000001",
                     "home 1 shut 5", "home 1 off 1 1",
                     "hold on", "wait", "wait 0", "wait x", "wait 86400001", "time 1",
                     "leds on", "leds 1"):
            sim.act(line)
        sim.act("load 1 1600")
        until(sim, box, "P,3,1,1600,0,0,0,0")
        sim.wait(0.2)
        assert box.ask(":90#") == "ERR,14"
        assert box.do(":65#") == "D,2,0,0,0,0,,0,0,0,0,,0,0"


def test_a_blank_eeprom_is_not_a_fault(start, tmp_path):
    with UpBox(start("--eeprom", tmp_path / "new.bin").address) as box:
        assert box.do(":33#") == "S,1,0,1,0"  # 12 V present, nothing else


def test_the_box_answers_without_waiting(start):  # FW-61
    sim = start().hold()
    with UpBox(sim.address) as box:
        for command in (":25#", ":32#", ":33#", ":40#", ":46#", ":53,131#", ":51,box.name#", ":60#", ":90#"):
            for _ in range(20):
                box.ask(command)  # raises if the box needs any of its time for the answer, which stands still


def test_hardware_tests_with_only_the_address_changed(start, tmp_path):
    sim = start("--eeprom", tmp_path / "eeprom.bin")
    r = subprocess.run([sys.executable, "-m", "pytest", "-v", "-rs", "-p", "no:cacheprovider",
                        str(FW / "tools" / "hwtest"), "--port", sim.address, "-k", NOT_PC_TIME], capture_output=True, text=True)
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
        with socket.create_connection(("127.0.0.1", sim.port), timeout=30) as s:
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
    sim.hold()
    with socket.create_connection(("127.0.0.1", sim.port), timeout=30) as s:
        s.sendall(b":32#:52,box.name,Gone#:25#:23#")
        answers = b""
        while answers.count(b"#") < 3:  # the box took all four together, so it saves now
            assert (got := s.recv(100)), answers
            answers += got
        assert answers.endswith(b"#OK#OK#")  # `:23#` has no answer yet, and the time stands still
    sim.sync()  # its Host is gone
    sim.wait(0.5)
    with UpBox(sim.address) as box:
        assert box.do(":33#").split(",")[2:4] == ["0", "1"]  # no error, nothing unsaved


def test_a_port_in_use_and_a_wrong_file_are_refused(start, program, tmp_path):
    sim = start()
    r = subprocess.run([program, "--port", str(sim.port)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 1 and "in use" in r.stderr

    other = tmp_path / "notes.txt"
    other.write_text("not an EEPROM")
    r = subprocess.run([program, "--port", "0", "--eeprom", str(other)], capture_output=True, text=True, timeout=60)
    assert r.returncode == 1 and "not an EEPROM image" in r.stderr
    assert other.read_text() == "not an EEPROM"


def example():
    """The shared profile (sw/protocol/testdata): commands up to `:55`, and what `:57#` answers then."""
    profile = json.loads((TESTDATA / "example.upbox.json").read_text(encoding="utf-8"))
    crc = (TESTDATA / "example.crc").read_text().strip()
    commands = [f":54,{profile['name']},{profile['revision']}#"]
    commands += [f":52,{k},{v}#" for k, v in profile["settings"].items()]
    return commands, f":55,{crc}#", f"F,{profile['name']},{profile['revision']},{crc},0,1", profile["settings"]


def begin_example(box):
    commands, commit, *_ = example()
    for c in commands:
        assert box.ask(c) == "OK", c
    return commit


def begin_commit(box):
    """The box works on `:55#` when this returns: it came together with a command that is answered at once."""
    commit = begin_example(box)
    box.serial.write(b":25#" + commit.encode())
    assert box.read_answer() == "OK"


def values(box):
    return {s["key"]: box.do(f":51,{s['key']}#") for s in box.settings() if s["scope"] == "P"}


@pytest.fixture
def old_profile(start, tmp_path):
    """An EEPROM file whose box runs a small profile, and what `:57#` answers there."""
    file = tmp_path / "old.bin"
    sim = start("--eeprom", file)
    with UpBox(sim.address) as box:
        box.do(":54,Old rig,1#")
        box.do(":52,po.2.name,Old camera#")
        crc = zlib.crc32("".join(f"{k}={v}\n" for k, v in {
            **{s["key"]: s["default"] for s in box.settings() if s["scope"] == "P"}, "po.2.name": "Old camera"
        }.items()).encode())
        box.do(f":55,{crc:08X}#")
        active = box.do(":57#")
        assert active == f"F,Old rig,1,{crc:08X},0,1"
    sim.kill()
    return file, active


def test_a_profile_loads_and_survives_a_power_cut(start, old_profile):
    file, _ = old_profile
    *_, active, settings = example()
    sim = start("--eeprom", file)
    with UpBox(sim.address) as box:
        sim.hold()
        begin_commit(box)
        sim.wait(3)
        assert box.read_answer() == "OK"
        assert box.do(":57#") == active
    sim.kill()
    with UpBox(start("--eeprom", file).address) as box:
        assert box.do(":57#") == active
        assert values(box) == {k: str(v) for k, v in settings.items()}
        assert box.do(":60#") == "P,3,1,1500,1,800,0,0"  # `boot` applies at this power-on


def test_a_disconnect_in_a_load_keeps_the_old_profile(start, old_profile):
    file, old = old_profile
    commands, commit, *_ = example()
    sim = start("--eeprom", file)
    for n in (1, 2, 50, len(commands)):
        with UpBox(sim.address) as box:
            for c in commands[:n]:
                box.do(c)
        with UpBox(sim.address) as box:
            assert box.ask(commit) == "ERR,20"
            assert box.do(":57#") == old
    sim.hold()
    for ms in (0, 5, 15, 30, 45):  # while the EEPROM is written, which takes at least 70 ms
        with UpBox(sim.address) as box:
            begin_commit(box)
            sim.wait(ms / 1000)
            assert box.serial.in_waiting == 0
            sim.act("unplug", "wait 200", "replug")  # the USB connection ends at this very time
        with UpBox(sim.address) as box:
            assert box.do(":57#") == old
            assert box.do(":33#") == "S,1,0,1,0"
    sim.kill()
    with UpBox(start("--eeprom", file).address) as box:
        assert box.do(":57#") == old


@pytest.mark.parametrize("ms", [0, 10, 20, 35, 50, 65, 80, 95, 110, 150])
def test_a_power_cut_while_a_profile_is_stored(start, old_profile, ms):
    """The old profile or the whole new one: the write takes at least 70 ms."""
    file, old = old_profile
    *_, new, settings = example()
    sim = start("--eeprom", file)
    with UpBox(sim.address) as box:
        sim.hold()
        begin_commit(box)
        sim.wait(ms / 1000)
        sim.kill()
    with UpBox(start("--eeprom", file).address) as box:
        active = box.do(":57#")
        print(f"{ms} ms: {active}")
        assert active in (old, new)
        assert box.do(":51,po.2.name#") == ("Old camera" if active == old else settings["po.2.name"])
        assert box.do(":33#") == "S,1,0,1,0"

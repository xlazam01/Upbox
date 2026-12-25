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
from conftest import FW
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


def test_the_input_carries_the_loads(start):  # FW-15
    sim = start()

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
        sim.line("12v 0")  # USB power
        until(box, "P,3,4,,4,,4,")
        assert reading() == (0, 0, 0)
        assert box.do(":33#").split(",")[3:] == ["40", "0"]  # no 12 V, a setting not saved, and no fault
        sim.line("12v 16000")
        time.sleep(0.2)
        assert reading() == (0, 16000, 0)


def test_the_ambient_sensor_comes_and_goes(start):
    sim = start("--speed", 10)
    with UpBox(sim.address) as box:
        assert box.ask(":90#") == "ERR,14"  # none at the start
        sim.line("ambient 4.8 87")
        until(box, "W,2,48,870,28", command=":90#")
        sim.line("ambient -12.5 60.3")
        until(box, "W,2,-125,603,-186", command=":90#")
        sim.line("ambient none")
        # 15 s of the box after the last reading, which is up to 5 s old: well within the 60 s of #340
        assert 0.8 < until(box, "ERR,14", command=":90#") < 3
        assert box.do(":33#") == "S,1,0,1,0"
        sim.line("ambient 125 0")
        until(box, "W,2,1250,0,-121", command=":90#")
        box.do(":22#")
    with UpBox(sim.address) as box:  # the sensor is outside the box and stays
        until(box, "W,2,1250,0,-121", command=":90#")


def test_the_dew_probes_come_and_go(start):
    sim = start()
    with UpBox(sim.address) as box:
        assert box.do(":65#") == "D,2,0,0,0,0,,0,0,0,0,"  # none at the start
        sim.line("probe 1 6.4")
        until(box, "D,2,0,0,0,0,64,0,0,0,0,", command=":65#")
        sim.line("probe 2 -12.5")
        until(box, "D,2,0,0,0,0,64,0,0,0,0,-125", command=":65#")
        sim.line("probe 1 none")
        until(box, "D,2,0,0,0,0,,0,0,0,0,-125", command=":65#")
        sim.line("probe 1 -40")
        sim.line("probe 2 125")
        until(box, "D,2,0,0,0,0,-400,0,0,0,0,1250", command=":65#")
        box.do(":22#")
    with UpBox(sim.address) as box:  # the probes are outside the box and stay
        assert box.do(":65#") == "D,2,0,0,0,0,-400,0,0,0,0,1250"


def test_dew_channels(start):  # FW-20, FW-03
    sim = start()
    with UpBox(sim.address) as box:
        for command in (":66,1,1,10#", ":66,2,1,50#"):
            assert box.do(command) == "OK"
        until(box, "D,2,1,1,10,1200,,1,1,50,600,", command=":65#")
        time.sleep(0.3)
        ma = int(box.do(":63#").split(",")[3])
        assert abs(ma - (15 + 1500 + 120 + 300)) <= 25  # the mean of the straps, over 100 ms
        sim.line("dewload 1 900")
        until(box, "D,2,1,1,10,900,,1,1,50,600,", command=":65#", timeout=5)
        box.do(":22#")
    with UpBox(sim.address) as box:
        until(box, "D,2,1,1,10,900,,1,1,50,600,", command=":65#")


def test_a_shorted_strap_latches_only_its_channel(start):  # FW-11, FW-12
    sim = start()
    with UpBox(sim.address) as box:
        box.do(":66,1,1,40#")
        box.do(":66,2,1,40#")
        until(box, "D,2,1,1,40,1200,,1,1,40,600,", command=":65#")
        sim.line("dewshort 1")
        until(box, "D,2,3,0,0,0,,1,1,40,600,", command=":65#")
        assert box.do(":33#") == "S,1,0,1,10"
        assert box.do(":60#").startswith("P,3,1,1500,")
        assert box.ask(":66,1,1,40#") == "ERR,21"
        box.do(":22#")
    with UpBox(sim.address) as box:
        until(box, "D,2,3,0,0,0,,1,1,40,600,", command=":65#")
        box.do(":67,1#")
        assert box.do(":65#").startswith("D,2,0,0,0,0,")
        box.do(":66,1,1,40#")
        until(box, "D,2,3,0,0,0,,1,1,40,600,", command=":65#")  # the short is still there
        sim.line("dewload 1 2500")
        time.sleep(0.1)
        box.do(":67,1#")
        box.do(":66,1,1,40#")
        until(box, "D,2,2,0,0,0,,1,1,40,600,", command=":65#")


def test_a_strap_that_takes_12_v_down(start):  # FW-10
    sim = start()
    with UpBox(sim.address) as box:
        box.do(":66,1,1,100#")
        time.sleep(1.3)  # 12 V steady for 1 s
        for losses in range(3):
            assert box.do(":33#").endswith(",0"), losses
            sim.line("12v 0\n12v 12000")
            time.sleep(0.1)
            assert box.do(":65#").startswith("D,2,1,1,0,0,") or losses == 2  # it does not heat now
            time.sleep(0.15)  # on again 200 ms after the loss; clean only after 100 ms more
        until(box, "D,2,2,0,0,0,,0,0,0,0,", command=":65#")
        assert box.do(":60#").startswith("P,3,1,1500,")


def dew_channel(box, n=1):
    """state, mode, duty, mA, probe"""
    return box.do(":65#").split(",")[2:][5 * n - 5:5 * n]


@pytest.mark.parametrize("optic, hours", [("bare", 0.5), ("strap", 0.5), ("lens", 1), ("plate", 1.5)])
def test_automatic_mode_settles(start, optic, hours):  # FW-21, #344
    sim = start("--speed", 1000)
    with UpBox(sim.address) as box:
        sim.line("ambient 8 93.3")
        sim.line(f"optic 1 {optic}")
        until(box, "W,2,80,933,70", command=":90#")
        box.do(":66,1,2#")
        time.sleep(hours * 3.6)
        for _ in range(40):  # 25 s of the box or more between two
            state, mode, duty, _, probe = dew_channel(box)
            assert (state, mode) == ("1", "2") and 0 <= int(duty) <= 100
            assert abs(int(probe) - 100) <= 10
            time.sleep(0.025)


def test_automatic_mode_needs_no_host(start):  # FW-24, #344
    sim = start("--speed", 1000)
    with UpBox(sim.address) as box:
        sim.line("ambient 8 93.3")
        sim.line("optic 1 lens")
        until(box, "W,2,80,933,70", command=":90#")
        box.do(":66,1,2#")
    sim.line("unplug")
    time.sleep(0.5)
    sim.line("ambient 12 93.3")  # the dew point rises by 3.9 °C while nobody is there
    time.sleep(4)
    sim.line("replug")
    time.sleep(0.2)
    with UpBox(sim.address) as box:
        air = box.do(":90#").split(",")
        assert air[:4] == ["W", "2", "120", "933"]
        state, mode, duty, _, probe = dew_channel(box)
        assert (state, mode) == ("1", "2") and int(duty) > 0
        assert abs(int(probe) - int(air[4]) - 30) <= 10


def test_automatic_mode_with_lost_sensors(start):  # FW-22, FW-23, #344
    sim = start("--speed", 20)
    with UpBox(sim.address) as box:
        box.do(":52,dew.1.fallback,37#")
        sim.line("ambient 8 93.3")
        sim.line("probe 1 9.5")
        until(box, "W,2,80,933,70", command=":90#")
        box.do(":66,1,2#")
        time.sleep(0.2)
        assert 9 <= int(dew_channel(box)[2]) <= 13
        sim.line("probe 1 none")
        until(box, "D,2,1,2,70,1200,,0,0,0,0,", command=":65#", timeout=5)
        sim.line("ambient none")
        lost = time.monotonic()
        until(box, "D,2,1,2,37,1200,,0,0,0,0,", command=":65#", timeout=10)
        assert 50 < 20 * (time.monotonic() - lost) < 80  # 55 to 61 s of the box


def test_automatic_mode_at_the_start(start, tmp_path):  # FW-03, #344
    file = tmp_path / "eeprom.bin"
    sim = start("--eeprom", file)
    tool(sim, "set", "dew.1.boot", "2", "--save")
    sim.kill()
    sim = start("--eeprom", file, "--speed", 10)
    sim.line("ambient 8 93.3")
    with UpBox(sim.address) as box:
        until(box, "D,2,1,2,70,1200,,0,0,0,0,", command=":65#", timeout=5)
        box.do(":22#")
    with UpBox(sim.address) as box:
        until(box, "D,2,1,2,70,1200,,0,0,0,0,", command=":65#", timeout=0.4)  # 1 s after 12 V, not 5 s


def test_the_inside_air_and_the_mcu(start):  # SN-15
    sim = start("--speed", 10)
    with UpBox(sim.address) as box:
        until(box, "H,350,3300,,,,0,250,400,,,", command=":40#")
        assert box.do(":33#") == "S,1,0,1,0"
        sim.line("mcu 61.7")
        sim.line("inside 50.3 12.5")
        until(box, "H,617,3300,,,,10,503,125,,,", command=":40#")
        assert box.do(":33#") == "S,1,0,101,0"
        box.do(":52,box.warn_temp,510#")
        assert box.do(":40#") == "H,617,3300,,,,0,503,125,,,"
        assert box.do(":33#") == "S,1,0,41,0"  # the setting is not saved
        assert box.do(":63#") == "I,1,12000,1520,"  # 25.3 K warmer copper: 0.31 % more than 1515.5 mA
        box.do(":52,box.warn_temp,500#")
        sim.line("inside none")
        until(box, "H,617,3300,,,,0,,,,,", command=":40#")
        assert box.do(":33#") == "S,1,0,41,0"
        assert box.do(":63#") == "I,1,12000,1515,"
        slowest = 0
        for _ in range(100):
            begin = time.perf_counter()
            box.do(":40#")
            slowest = max(slowest, time.perf_counter() - begin)
        assert slowest < 0.02  # FW-61, with the sensor missing
        sim.line("inside -12.5 0")
        until(box, "H,617,3300,,,,0,-125,0,,,", command=":40#")


def until(box, wanted, timeout=5, command=":60#"):
    """The answer to `command` becomes `wanted`; returns how many seconds that took."""
    since = time.monotonic()
    while (answer := box.ask(command)) != wanted:
        assert time.monotonic() - since < timeout, answer
        time.sleep(0.005)
    return time.monotonic() - since


def test_an_overload_latches_only_its_output_until_it_is_cleared(start):  # FW-10, FW-12
    sim = start()
    with UpBox(sim.address) as box:
        box.do(":61,2,1#")
        box.do(":61,3,1#")
        time.sleep(0.2)  # the inrush time
        sim.line("load 2 3200")
        until(box, "P,3,1,1500,1,3200,1,300")
        time.sleep(0.5)
        sim.line("load 2 3500")  # above 1.1 times
        assert 1.5 < until(box, "P,3,1,1500,2,0,1,300") < 2.5
        assert box.do(":33#") == "S,1,0,1,2"
        assert box.ask(":61,2,1#") == "ERR,21"
        box.do(":62,2#")
        assert box.do(":60#") == "P,3,1,1500,0,0,1,300"
        assert box.do(":33#") == "S,1,0,1,0"
        box.do(":61,2,1#")
        assert until(box, "P,3,1,1500,2,0,1,300") > 1.5  # it is still there
        box.do(":62,2#")
        sim.line("load 2 5000")  # above 1.5 times
        time.sleep(0.2)
        box.do(":61,2,1#")
        assert until(box, "P,3,1,1500,2,0,1,300") < 0.5
        sim.line("load 2 900")
        box.do(":62,2#")
        box.do(":61,2,1#")
        time.sleep(0.3)
        assert box.do(":60#") == "P,3,1,1500,1,900,1,300"


def test_a_short_latches_only_its_output_and_survives_a_restart(start):  # FW-11, FW-03
    sim = start()
    with UpBox(sim.address) as box:
        box.do(":61,2,1#")
        box.do(":61,3,1#")
        sim.line("short 3")
        assert until(box, "P,3,1,1500,1,800,3,0") < 0.5
        assert box.do(":33#") == "S,1,0,1,4"
        box.do(":22#")
    with UpBox(sim.address) as box:
        assert box.do(":60#") == "P,3,1,1500,1,800,3,0"
        assert box.ask(":61,3,1#") == "ERR,21"
        box.do(":62,3#")
        assert box.do(":60#") == "P,3,1,1500,1,800,0,0"
        box.do(":61,3,1#")
        assert until(box, "P,3,1,1500,1,800,3,0") < 1  # a lasting short
        sim.line("load 3 300")
        box.do(":62,3#")
        box.do(":61,3,1#")  # without waiting: the box itself gives the switch its 100 ms
        time.sleep(0.4)
        assert box.do(":60#") == "P,3,1,1500,1,800,1,300"


def light(box):
    """[set, actual, state] of `:80#`."""
    tag, cover, angle, *values, servo_ma, servo_temp = box.do(":80#").split(",")
    assert (tag, cover, angle, servo_ma, servo_temp) == ("C", "0", "", "", "")
    return [int(v) for v in values]


def test_the_light_and_its_power_cap(start):  # FW-42
    sim = start("--speed", 10)
    with UpBox(sim.address) as box:
        assert light(box) == [0, 0, 0]
        assert box.ask(":83,100#") == "ERR,19"
        box.do(":52,fp.fitted,1#")
        idle = int(box.do(":63#").split(",")[3])
        box.do(":83,200#")
        until(box, "C,0,,200,200,1,,", command=":80#")
        assert 18 <= int(box.do(":63#").split(",")[3]) - idle <= 21
        assert box.ask(":83,201#") == "ERR,7"  # above fp.light_max
        box.do(":52,fp.light_max,1500#")
        box.do(":83,1500#")
        time.sleep(0.8)
        wanted, actual, state = light(box)
        assert (wanted, state) == (1500, 2) and 645 <= actual <= 665  # 0.6 W at 9.1 V
        sim.line("12v 13800")
        time.sleep(0.5)
        wanted, actual, state = light(box)
        assert (wanted, state) == (1500, 2) and 540 <= actual <= 560  # at 10.9 V
        sim.line("panel 9500")
        until(box, "C,0,,1500,1500,1,,", command=":80#")
        box.do(":22#")
    with UpBox(sim.address) as box:
        assert light(box) == [0, 0, 0]


@pytest.mark.parametrize("fault", ["short", "ground", "none"])
def test_a_faulty_panel_switches_the_light_off(start, fault):  # FW-42
    sim = start()
    with UpBox(sim.address) as box:
        box.do(":52,fp.fitted,1#")
        box.do(":83,100#")
        until(box, "C,0,,100,100,1,,", command=":80#")
        sim.line(f"panel {fault}")
        assert until(box, "C,0,,0,0,3,,", command=":80#") < 0.8
        assert box.do(":33#") == "S,1,0,41,800"
        assert box.ask(":83,100#") == "ERR,21"
        sim.line("panel 2500")
        box.do(":86#")
        assert box.do(":33#") == "S,1,0,41,0"
        time.sleep(0.5)
        assert light(box) == [0, 0, 0]
        box.do(":83,100#")
        until(box, "C,0,,100,100,1,,", command=":80#")
        sim.line("12v 0")
        until(box, "C,0,,0,0,0,,", command=":80#")
        sim.line("12v 12000")
        time.sleep(0.5)
        assert light(box) == [0, 0, 0]


def test_the_light_when_12_v_moves(start):  # FW-42, #357
    sim = start()
    with UpBox(sim.address) as box:
        box.do(":52,fp.fitted,1#")
        for i in range(8):  # at another moment between two measurements of the input each time
            box.do(":83,100#")
            until(box, "C,0,,100,100,1,,", command=":80#")
            time.sleep(0.013 * i)
            sim.line("12v 0")
            until(box, "C,0,,0,0,0,,", command=":80#")
            assert box.do(":33#").split(",")[4] == "0"
            sim.line("12v 12000")
            until(box, "S,1,0,41,0", command=":33#")
        ms = ["12v 14500"] * 150 + ["12v 12000"] * 50 + ["12v 14500"]  # each line acts for 1 ms
        for i in range(4):
            box.do(":83,0#")  # forgets the jumps before: five of them switch it off
            box.do(":83,100#")
            until(box, "C,0,,100,100,1,,", command=":80#")
            time.sleep(0.023 * i)
            sim.line("\n".join(ms))
            time.sleep(1)
            assert light(box) == [100, 100, 1]
            sim.line("12v 12000")
            time.sleep(0.1)


def fan(box):
    """[state, duty, rpm] of `:88#`; rpm is None while it is not known."""
    tag, *values = box.do(":88#").split(",")
    assert tag == "A"
    return [int(v) if v else None for v in values]


def until_fan(box, state, timeout=20):
    end = time.monotonic() + timeout
    while fan(box)[0] != state:
        assert time.monotonic() < end, f"{fan(box)}, not state {state}"
        time.sleep(0.01)


def input_ma(box):
    return int(box.do(":63#").split(",")[3])


def test_the_fan_follows_the_temperature(start):  # FW-44, FN-08
    sim = start("--speed", 20)
    with UpBox(sim.address) as box:
        idle = input_ma(box)
        sim.line("mcu 60")
        time.sleep(0.5)
        assert fan(box) == [0, 0, 0]
        assert input_ma(box) == idle  # nothing draws current from the Fan Output
        sim.line("mcu 44")
        time.sleep(0.2)
        box.do(":52,fan.fitted,1#")
        until_fan(box, 2)
        time.sleep(1.5)
        state, duty, rpm = fan(box)
        assert (state, duty) == (2, 60) and 1800 <= rpm <= 1950
        assert input_ma(box) >= idle + 50
        sim.line("mcu 50")
        time.sleep(1.5)
        state, duty, rpm = fan(box)
        assert (state, duty) == (2, 100) and 2970 <= rpm <= 3060
        sim.line("12v 0")
        until_fan(box, 1)
        assert fan(box) == [1, 0, 0]
        sim.line("12v 12000")
        until_fan(box, 2)
        sim.line("mcu 37.9")
        until_fan(box, 1)
        assert box.do(":33#") == "S,1,0,41,0"


def test_a_fan_that_stops_and_starts_again(start):  # FN-08
    sim = start("--speed", 20)
    with UpBox(sim.address) as box:
        sim.line("mcu 50")
        box.do(":52,fan.fitted,1#")
        until_fan(box, 2)
        time.sleep(0.5)
        sim.line("fan stall")
        until_fan(box, 3)
        assert box.do(":33#") == "S,1,0,41,1000"
        until_fan(box, 2)
        assert box.do(":33#") == "S,1,0,41,0"


def dropout(sim, ms):
    sim.line("\n".join(["12v 0"] * ms + ["12v 12000"]))  # each line acts for 1 ms


def test_dropouts_of_12_v_are_no_stall(start):  # FN-08; each gave a false stall on the bench
    sim = start("--speed", 20)
    with UpBox(sim.address) as box:
        def until_rpm(least):
            end = time.monotonic() + 20
            while True:
                state, duty, rpm = fan(box)
                assert state in (1, 2) and box.do(":33#").split(",")[4] == "0"
                if state == 2 and rpm is not None and rpm >= least:
                    return duty
                assert time.monotonic() < end, f"{rpm} rpm"
                time.sleep(0.005)

        sim.line("mcu 50")
        box.do(":52,fan.fitted,1#")
        until_rpm(2500)
        for ms in (5, 20, 50, 100, 300, 5, 50, 300, 1000, 2000):
            dropout(sim, ms)
            end = time.monotonic() + 5
            while (fan(box)[2] or 0) >= 2000:  # the dropout has shown
                assert time.monotonic() < end, f"no dropout of {ms} ms"
            until_rpm(2500)
        sim.line("fan blocked")
        until_fan(box, 3)
        restarts, before = 0, 0
        end = time.monotonic() + 20
        while (now := fan(box))[0] != 4:
            restarts += now[1] == 100 and before == 0
            before = now[1]
            assert time.monotonic() < end
            time.sleep(0.005)
        assert restarts == 3  # no dropout used one


@pytest.mark.parametrize("ms", [50, 1000])
def test_a_dropout_at_the_lowest_duty(start, ms):  # FN-08
    sim = start("--speed", 10)
    with UpBox(sim.address) as box:
        sim.line("mcu 40")
        box.do(":52,fan.fitted,1#")
        time.sleep(1.5)
        assert fan(box)[:2] == [2, 20]
        dropout(sim, ms)
        time.sleep(0.5 + ms / 10000)  # 5 s of the box, the fan turns since 0.5 to 1 s
        assert fan(box)[:2] == [2, 100]
        time.sleep(1)
        state, duty, rpm = fan(box)
        assert (state, duty) == (2, 20) and rpm >= 600


@pytest.mark.parametrize("trouble, duty", [("blocked", 100), ("short", 0)])
def test_a_fan_that_fails_to_start(start, trouble, duty):  # FN-08
    sim = start("--speed", 20)
    with UpBox(sim.address) as box:
        sim.line("mcu 50")
        sim.line(f"fan {trouble}")
        box.do(":52,fan.fitted,1#")
        until_fan(box, 3)
        until_fan(box, 4)
        assert fan(box) == [4, duty, 0]
        assert box.do(":33#") == "S,1,0,41,1000"
        sim.line("fan ok")
        time.sleep(1)
        assert fan(box)[0] == 4
        box.do(":89#")
        until_fan(box, 2)
        assert box.do(":33#") == "S,1,0,41,0"


def test_wrong_lines_change_nothing(start):
    sim = start()
    with UpBox(sim.address) as box:
        for line in ("", "load", "load 1", "load 0 100", "load 4 100", "load 1 -1", "load 1 50001", "load 1 100 2",
                     "short", "short 0", "short 4", "short 1 2", "shorted 1",
                     "ambient", "ambient 20", "ambient off", "ambient 126 50", "ambient 20 101", "ambient 20 50 1",
                     "probe", "probe 1", "probe 0 20", "probe 5 20", "probe 1 -41", "probe 1 126", "probe 1 off",
                     "dewload", "dewload 1", "dewload 0 100", "dewload 3 100", "dewload 1 50001", "dewshort", "dewshort 3",
                     "optic", "optic 1", "optic 1 moon", "optic 0 bare", "optic 3 bare", "optic 1 bare 2",
                     "fan", "fan off", "fan ok 1"):
            sim.line(line)
        sim.line("load 1 1600")
        until(box, "P,3,1,1600,0,0,0,0")
        time.sleep(0.2)
        assert box.ask(":90#") == "ERR,14"
        assert box.do(":65#") == "D,2,0,0,0,0,,0,0,0,0,"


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
        box.do(f":55,{crc:08X}#", 3)
        active = box.do(":57#")
        assert active == f"F,Old rig,1,{crc:08X},0,1"
    sim.kill()
    return file, active


def test_a_profile_loads_and_survives_a_power_cut(start, old_profile):
    file, _ = old_profile
    *_, active, settings = example()
    sim = start("--eeprom", file)
    with UpBox(sim.address) as box:
        assert box.do(begin_example(box), 3) == "OK"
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
    for ms in (0, 5, 15, 30, 45):  # while the EEPROM is written, which takes at least 70 ms
        with UpBox(sim.address) as box:
            begin_example(box)
            box.serial.write(commit.encode())
            time.sleep(ms / 1000)
            if box.serial.in_waiting:  # a slow PC: it is stored already, too late for this test
                pytest.skip(f"answered within {ms} ms")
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
        commit = begin_example(box)
        box.serial.write(commit.encode())
        time.sleep(ms / 1000)
        sim.kill()
    with UpBox(start("--eeprom", file).address) as box:
        active = box.do(":57#")
        print(f"{ms} ms: {active}")
        assert active in (old, new)
        assert box.do(":51,po.2.name#") == ("Old camera" if active == old else settings["po.2.name"])
        assert box.do(":33#") == "S,1,0,1,0"

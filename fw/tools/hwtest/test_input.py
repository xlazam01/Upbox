# SPDX-License-Identifier: GPL-3.0-or-later
"""Issues #338 and #339, the 12 V input. Only plausible values: the accuracy needs a meter (test plan 4.7 and 4.8)."""
import time

POWER, SAFE_MODE = 1 << 0, 1 << 5


def test_input(box):  # FW-08, FW-15
    time.sleep(0.3)  # the box reads its supply every 100 ms
    flags = int(box.do(":33#").split(",")[3], 16)
    fields = box.do(":63#").split(",")
    assert fields[0] == "I" and len(fields) == 5
    if flags & SAFE_MODE:
        assert fields[1:4] == ["", "", ""]
        return
    state, mv, ma = map(int, fields[1:4])
    assert (state == 1) == bool(flags & POWER)  # else no 12 V, latched, or held off by the voltage
    if state == 1:
        assert 9000 <= mv <= 17000
        outputs = box.do(":60#").split(",")[3::2]
        assert ma >= 0.9 * sum(int(o) for o in outputs if o) - 100  # the input carries them all
    else:
        assert ma < 50
    assert box.ask(":63,1#") == "ERR,7"


def test_release(box):  # FW-13: without a latch it changes nothing
    time.sleep(0.3)
    before = box.do(":63#").split(",")
    if before[1] == "2":
        return  # a latch of a real overload is for the user
    answer = box.ask(":64#")
    if before[1] == "":
        assert answer == "ERR,19"  # safe mode
    else:
        assert answer == ("OK" if before[1] == "1" else "ERR,7")
    assert box.do(":63#").split(",")[1] == before[1]
    assert box.ask(":64,1#") == "ERR,7"

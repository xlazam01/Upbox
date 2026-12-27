# SPDX-License-Identifier: GPL-3.0-or-later
"""Issue #354, the servo bus. The test marked `outputs` switches the supply of the Flat Panel Port on and pings the servo
1000 times (test plan 8.5). The servo does not move."""
import time

import pytest


def test_bad_servo_commands(box):
    for command in (":87,0#", ":87,-1#", ":87,1001#", ":87,x#", ":87,1,1#"):
        assert box.ask(command) == "ERR,7"
    if box.do(":51,fp.fitted#") == "0":
        assert box.ask(":87,1#") == "ERR,19"
    fields = box.do(":87#").split(",")
    assert fields[0] == "V" and len(fields) == 5


@pytest.mark.outputs
def test_a_thousand_pings(connect):  # FW-43
    with connect() as b:
        time.sleep(0.3)  # the box reads its supply every 100 ms
        if b.do(":60#").split(",")[2] == "4":
            pytest.skip("needs 12 V")
        b.do(":52,fp.fitted,1#")  # a running value, which the restart below ends
        b.do(":86#")
        try:
            b.do(":87,1000#")
            began = time.monotonic()
            deadline = time.monotonic() + 30
            while (fields := b.do(":87#").split(","))[1] == "1" and time.monotonic() < deadline:
                time.sleep(0.05)
            took = time.monotonic() - began
        finally:
            b.do(":22#")
    time.sleep(1.0)
    if fields[1:4] == ["3", "3", "0"]:
        pytest.skip("no servo with the ID fp.servo_id answers")
    print(f"1000 pings took {took:.2f} s")
    assert fields == ["V", "2", "1000", "1000", "0"], f"after {took:.2f} s"  # the box ends a test after 8 s

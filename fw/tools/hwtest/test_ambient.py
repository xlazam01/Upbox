# SPDX-License-Identifier: GPL-3.0-or-later
"""Issue #340, the Ambient Sensor. Only plausible values: the accuracy needs a reference (test plan 9.2)."""


def test_ambient(box):
    answer = box.ask(":90#")
    if answer != "ERR,14":  # none plugged in
        tag, source, t, rh, dew = answer.split(",")
        assert (tag, source) == ("W", "2")
        assert -400 <= int(t) <= 600 and 0 <= int(rh) <= 1000
        assert int(dew) <= int(t)
    assert box.ask(":90,1#") == "ERR,7"

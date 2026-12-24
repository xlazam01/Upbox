# SPDX-License-Identifier: GPL-3.0-or-later
"""Issue #341, the Dew Probes. Only plausible values: the accuracy needs known temperatures (test plan 9.4)."""


def test_dew_probes(box):
    tag, count, *fields = box.do(":65#").split(",")
    assert (tag, count) == ("D", "2") and len(fields) == 10
    for probe in fields[4::5]:
        assert probe == "" or -400 <= int(probe) <= 1250
    assert box.ask(":65,1#") == "ERR,7"

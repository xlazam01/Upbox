# SPDX-License-Identifier: GPL-3.0-or-later
"""Issue #336 on the prototype and on the simulator: loading a Rig Profile.

`:55` stores settings, so on a real box these tests run only with --save-settings. The box gets its own settings back at
the end. It then names a profile, "Before hwtest" if it had none.
"""
import time
import zlib

import pytest


def profile_crc(settings):
    return f"{zlib.crc32(''.join(f'{k}={settings[k]}' + chr(10) for k in sorted(settings)).encode('ascii')):08X}"


def begin(box, name, revision, settings):
    box.do(f":54,{name},{revision}#")
    for key, value in settings.items():
        box.do(f":52,{key},{value}#")


def load(box, name, revision, settings):
    """Returns how long `:55` took."""
    begin(box, name, revision, settings)
    start = time.perf_counter()
    assert box.ask(f":55,{profile_crc(settings)}#", 10) == "OK"
    return time.perf_counter() - start


@pytest.fixture
def before(connect, restarted):
    with restarted() as b:  # the stored settings only: they are stored again at the end
        settings = {s["key"]: b.do(f":51,{s['key']}#") for s in b.settings() if s["scope"] == "P"}
        active = b.do(":57#").split(",")
    yield settings
    with connect() as b:
        load(b, active[1] or "Before hwtest", active[2] or 1, settings)


def active(box):
    return box.do(":57#").split(",")[1:]


@pytest.mark.saves
def test_load_within_3_s_and_kept_over_a_restart(connect, before):
    new = {**before, "po.3.name": "hwtest", "dew.4.name": "fifteen letters"}
    with connect() as b:
        seconds = load(b, "hwtest", 2, new)
        print(f":55 took {seconds * 1000:.0f} ms")
        assert seconds < 3
        assert active(b) == ["hwtest", "2", profile_crc(new), "0", "1"]
        assert b.ask(":22#") == "OK"
        b.close()
        time.sleep(1.0)
    with connect() as b:
        assert active(b) == ["hwtest", "2", profile_crc(new), "0", "1"]
        assert b.do(":51,po.3.name#") == "hwtest"


@pytest.mark.saves
def test_a_wrong_crc_or_a_lost_connection_keeps_the_old_profile(connect, before):
    new = {**before, "po.3.name": "never active"}
    with connect() as b:
        was = active(b)
        begin(b, "hwtest", 3, new)
        assert b.ask(":55,00000000#", 3) == "ERR,20"
        assert b.ask(":52,box.name,x#") == "ERR,7"
        assert b.do(":58#") == "box.name"
        assert active(b) == was
    with connect() as b:
        assert b.ask(f":55,{profile_crc(new)}#", 3) == "ERR,20"  # dropped with the connection
        assert active(b) == was
        assert b.do(":51,po.3.name#") == before["po.3.name"]

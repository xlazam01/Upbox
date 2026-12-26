# SPDX-License-Identifier: GPL-3.0-or-later
"""Issue #337: `upbox.py profile save`, `load` and `diff`, and the files against those of the .NET library (#381)."""
import builtins
import json
import subprocess
import sys

import pytest
import rig_profile
import serial
import upbox
from conftest import FW
from rig_profile import ProfileError
from upbox import UpBox, UpBoxError

PROTOCOL = FW.parent / "sw" / "protocol"
SHARED = PROTOCOL / "dotnet" / "UpBox.Protocol.Tests" / "RigProfiles"  # RigProfileTests.cs compares with the same files
VECTOR = PROTOCOL / "testdata"
KNOWN = [dict(zip(("key", "scope", "type", "min", "max", "default"), line.split(",")))
         for line in (SHARED / "settings.txt").read_text(encoding="utf-8").splitlines()]
EXAMPLE = {"dew.1.name": "Main scope", "dew.1.offset": "30", "mot.1.max": "60000", "mot.1.name": "Esprit focuser",
           "mot.1.run_ma": "800", "po.2.boot": "1", "po.2.name": "Camera", "po.2.protect": "1"}


def box_values(**changes):
    """What a box answers for every setting, its Box Settings too."""
    secrets = {"box.name": "Secret shed", "cal.in.gain": "10123", "fan.rpm": "4321"}
    return {**{s["key"]: s["default"] for s in KNOWN}, **secrets, **changes}


def small(settings="", host="", revision="3"):
    return (f'{{"format": "upbox-profile", "format_version": 1, "name": "A", "revision": {revision}, "notes": "", '
            f'"settings": {{{settings}}}, "host": {{{host}}}}}').encode()


# --- the file, without a box

@pytest.mark.parametrize("name", ["example", "texts", "numbers"])
def test_files_are_byte_for_byte_those_of_the_net_library(name):
    data = (SHARED / f"{name}.upbox.json").read_bytes()
    assert rig_profile.parse(data).to_bytes() == data


def test_a_profile_made_from_box_answers_is_the_file_of_the_net_library():
    settings = rig_profile.from_box(KNOWN, box_values(**EXAMPLE))
    backwards = dict(reversed(settings.items()))
    made = rig_profile.RigProfile("Esprit 100", 3, "Camera on output 2, mount on output 3.", backwards, {})
    assert made.to_bytes() == (SHARED / "example.upbox.json").read_bytes()


def test_crc_vectors():
    vectors = dict(line.split() for line in (SHARED / "crc.txt").read_text().splitlines())
    assert rig_profile.crc({}, KNOWN) == vectors["defaults"]
    assert rig_profile.crc({**EXAMPLE, "zz.new": "5"}, KNOWN) == vectors["example"]
    shared = rig_profile.read(VECTOR / "example.upbox.json")
    assert rig_profile.crc(shared.settings, KNOWN) == (VECTOR / "example.crc").read_text().strip()


def test_a_file_never_contains_box_data():
    text = rig_profile.RigProfile("A", 1, "", rig_profile.from_box(KNOWN, box_values()), {}).to_bytes().decode()
    for s in KNOWN:
        assert (f'"{s["key"]}"' in text) == (s["scope"] == "P")
        if s["scope"] == "B":
            with pytest.raises(ProfileError, match="belongs to the box"):
                rig_profile.parse(small(f'"{s["key"]}": 1'))
    assert not any(secret in text for secret in ("Secret shed", "10123", "4321"))

    newer = [*KNOWN, dict(key="lamp.gain", scope="B", type="i", min="0", max="9", default="1")]
    profile = rig_profile.parse(small('"lamp.gain": 7'))
    assert "lamp.gain" not in rig_profile.from_box(newer, box_values(**{"lamp.gain": "7"}))
    assert profile.check(newer)[0] == ["lamp.gain: belongs to the box, not to a Rig Profile"]
    with pytest.raises(ProfileError, match="lamp.gain"):
        profile.with_settings({}, newer)


@pytest.mark.parametrize("data, reason", [
    (b"", "line 1"), (small()[:-1], "line 1"), (b"\xff", "UTF-8"), (b"[]", "not a Rig Profile"),
    (small().replace(b'version": 1', b'version": 2'), "only version 1"),
    (small().replace(b'version": 1', b'version": "1"'), "only version 1"),
    (small().replace(b'"notes": "", ', b""), "notes: is missing"),
    (small().replace(b'"notes"', b'"serial": "x", "notes"'), "serial: a Rig Profile has no such field"),
    (small().replace(b'"A"', b'"' + b"a" * 25 + b'"'), "1 to 24"), (small().replace(b'"A"', b'"a,b"'), "ASCII"),
    (small(revision="0"), "revision"), (small(revision="1.0"), "revision"), (small(revision="true"), "revision"),
    (small('"led.on": 1, "led.on": 0'), "twice"), (small('"led.on": true'), "led.on"), (small('"led.on": 1.0'), "led.on"),
    (small('"led.on": -0'), "led.on"), (small('"po.2.name": "a#b"'), "po.2.name"), (small('"a=b": 1'), "possible key"),
    (small(host='"x": NaN'), "NaN"), (small(host='"x": "\\ud800"'), "half a character"),
    (small(host='"x": ' + "[" * 70 + "]" * 70), "levels"), (small(host='"x": ' + "[" * 99999 + "]" * 99999), "levels"),
], ids=lambda value: value if isinstance(value, str) else "file")
def test_a_bad_file_is_refused(data, reason):
    with pytest.raises(ProfileError, match=reason):
        rig_profile.parse(data)


def test_a_value_out_of_range_is_a_problem_and_other_keys_are_listed():
    profile = rig_profile.parse(small('"mot.1.run_ma": 1101, "po.2.boot": "1", "po.2.name": "sixteen letters!", "zz.new": 5'))
    problems, missing, unknown = profile.check(KNOWN)
    assert [p.split(":")[0] for p in problems] == ["mot.1.run_ma", "po.2.boot", "po.2.name"]
    assert "1101 is not possible, only 50 to 1100" in problems[0]
    assert unknown == ["zz.new"] and len(missing) == 114


def test_a_file_that_only_has_other_line_ends_is_left_alone(tmp_path):
    file = tmp_path / "a.upbox.json"
    data = (SHARED / "example.upbox.json").read_bytes().replace(b"\n", b"\r\n")
    file.write_bytes(data)
    assert not rig_profile.write(file, rig_profile.read(file))
    assert file.read_bytes() == data
    assert [p.name for p in tmp_path.iterdir()] == [file.name]


# --- the commands, on the simulator

def tool(sim, *args, answer="", code=0):
    r = subprocess.run([sys.executable, str(FW / "tools" / "upbox.py"), "--port", sim.address, *map(str, args)],
                       capture_output=True, text=True, input=answer)
    assert r.returncode == code, r.stdout + r.stderr
    return r.stdout + r.stderr


def active(sim):
    with UpBox(sim.address) as box:
        return box.do(":57#")


@pytest.fixture
def sim(start, tmp_path):
    """A box with the shared example loaded and a Box Name."""
    s = start("--eeprom", tmp_path / "eeprom.bin")
    tool(s, "set", "box.name", "Secret shed", "--save")
    tool(s, "profile", "load", VECTOR / "example.upbox.json", "--yes")
    return s


def test_save_reset_load_gives_the_same_crc_and_settings(sim, tmp_path):
    before, file, again = active(sim), tmp_path / "rig.upbox.json", tmp_path / "again.upbox.json"
    crc = (VECTOR / "example.crc").read_text().strip()
    assert before == f"F,Example rig,3,{crc},0,1"
    assert crc in tool(sim, "profile", "save", file)
    assert "Secret shed" not in file.read_text() and "51AB00000001" not in file.read_text()

    tool(sim, "raw", ":24#")
    tool(sim, "save")
    assert crc not in active(sim)
    tool(sim, "profile", "diff", file, code=1)

    assert crc in tool(sim, "profile", "load", file, answer="y\n")
    assert active(sim) == before
    assert "0 settings differ" in tool(sim, "profile", "diff", file)
    assert "already" in tool(sim, "profile", "load", file)  # and does not ask
    tool(sim, "profile", "save", again)
    assert again.read_bytes() == file.read_bytes()
    assert tool(sim, "get", "box.name").strip() == "Secret shed"

    # the settings part is that of the shared file: same order, same spelling
    shared = json.loads((VECTOR / "example.upbox.json").read_text(encoding="utf-8"))
    assert list(json.loads(file.read_text())["settings"].items()) == list(shared["settings"].items())


@pytest.mark.parametrize("answer", ["n\n", "\n", ""])
def test_load_shows_the_changes_and_writes_nothing_without_a_yes(sim, monkeypatch, capsys, answer):
    before, sent, asked = active(sim), [], []

    def ask(box, command, timeout=10.0, original=UpBox.ask):
        sent.append(command)
        return original(box, command, timeout)

    def reply(question):
        asked.append((question, capsys.readouterr().out))
        if not answer:
            raise EOFError
        return answer.strip()

    monkeypatch.setattr(UpBox, "ask", ask)
    monkeypatch.setattr(builtins, "input", reply)
    monkeypatch.setattr(sys, "argv", ["upbox.py", "--port", sim.address, "profile", "load", str(SHARED / "example.upbox.json")])
    with pytest.raises(UpBoxError, match="not loaded"):
        upbox.main()
    [(_, shown)] = asked
    assert "po.3.name" in shown and "Mount" in shown and "21 settings differ" in shown
    assert {c[:3] for c in sent} == {":32", ":50", ":51", ":53", ":57"}  # only questions
    monkeypatch.undo()
    assert active(sim) == before


@pytest.mark.parametrize("stop_at", [":54", ":52,dew.1.boot", ":52,mot.2.max", ":52,po.4.trip_ma", ":55"])
@pytest.mark.parametrize("how", ["Ctrl+C", "cable", "power"])
def test_an_interrupted_load_keeps_the_old_profile(sim, start, tmp_path, monkeypatch, stop_at, how):
    before = active(sim)

    def ask(box, command, timeout=10.0, original=UpBox.ask):
        if command.startswith(stop_at):
            if how == "power":
                sim.kill()
            elif how == "cable":
                box.close()
            raise KeyboardInterrupt if how == "Ctrl+C" else serial.SerialException("gone")
        return original(box, command, timeout)

    profile = rig_profile.read(SHARED / "example.upbox.json")
    with UpBox(sim.address) as box:
        known = box.settings()
        monkeypatch.setattr(UpBox, "ask", ask)
        with pytest.raises((KeyboardInterrupt, serial.SerialException, UpBoxError)):
            box.load_profile(profile, known)
        monkeypatch.undo()
    if how != "power":
        assert active(sim) == before
        sim.kill()
    assert active(start("--eeprom", tmp_path / "eeprom.bin")) == before


def test_a_profile_the_box_refuses_keeps_the_old_one(sim, tmp_path):
    before, file = active(sim), tmp_path / "bad.upbox.json"
    file.write_bytes(small('"mot.1.run_ma": 100, "mot.1.hold_ma": 200'))
    out = tool(sim, "profile", "load", file, "--yes", code=1)
    assert "keeps the old one" in out and "mot.1." in out.splitlines()[-1]
    assert active(sim) == before

    file.write_bytes(small('"mot.1.run_ma": 5000'))
    assert "5000 is not possible, only 50 to 1100" in tool(sim, "profile", "load", file, "--yes", code=1)
    assert active(sim) == before


def test_missing_keys_get_the_default_and_unknown_ones_are_left_out_after_a_question(sim, tmp_path):
    file = tmp_path / "hand.upbox.json"
    file.write_bytes(small('"po.2.name": "Only this", "zz.new": 5'))
    assert "zz.new" in tool(sim, "profile", "diff", file, code=1)
    out = tool(sim, "profile", "load", file, answer="y\n")
    assert "Load it without the settings this firmware does not know?" in out and "default counts: dew.1.boot" in out
    assert tool(sim, "get", "po.2.name").strip() == "Only this"
    assert tool(sim, "get", "dew.1.name").strip() == ""


def test_saving_over_a_file_asks_and_keeps_what_the_box_does_not_have(sim, tmp_path):
    file = tmp_path / "rig.upbox.json"
    host = '"sky": 1.50, "by": {"other": [1E+3]}'
    file.write_bytes(small('"zz.new": 5', host=host, revision="7").replace(b'"notes": ""', '"notes": "můj"'.encode()))
    before = file.read_bytes()
    assert "not saved" in tool(sim, "profile", "save", file, answer="n\n", code=1)
    assert file.read_bytes() == before

    tool(sim, "profile", "save", file, answer="y\n")
    saved = rig_profile.read(file)
    assert (saved.name, saved.revision, saved.notes, saved.settings["zz.new"]) == ("A", 8, "můj", "5")
    assert '"sky": 1.50,' in file.read_text(encoding="utf-8") and "1E+3" in file.read_text(encoding="utf-8")
    assert "already has these settings, revision 8" in tool(sim, "profile", "save", file)

    tool(sim, "set", "po.3.name", "new")
    tool(sim, "profile", "save", file, "--yes")
    assert rig_profile.read(file).revision == 9

    file.write_text("my notes")
    assert "FAIL" in tool(sim, "profile", "save", file, "--yes", code=1)
    assert file.read_text() == "my notes"


def test_name_and_revision_of_a_new_file(sim, start, tmp_path):
    def saved(box, file, *args):
        tool(box, "profile", "save", tmp_path / file, *args)
        profile = rig_profile.read(tmp_path / file)
        return profile.name, profile.revision

    assert saved(sim, "a.upbox.json") == ("Example rig", 3)
    tool(sim, "set", "po.3.name", "new")
    assert saved(sim, "b.upbox.json") == ("Example rig", 4)
    assert saved(sim, "c.upbox.json", "--name", "Other") == ("Other", 1)
    sim.kill()
    fresh = start()
    assert saved(fresh, "Shed 2.upbox.json") == ("Shed 2", 1)
    assert "--name" in tool(fresh, "profile", "save", tmp_path / ("x" * 25 + ".upbox.json"), code=1)
    assert "named <something>.upbox.json" in tool(fresh, "profile", "save", tmp_path / "x.json", code=1)

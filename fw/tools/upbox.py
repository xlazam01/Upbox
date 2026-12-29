# SPDX-License-Identifier: GPL-3.0-or-later
"""Talk to an UpBox over USB, or to the simulator (docs/PROTOCOL.md). Needs pyserial.

  python fw/tools/upbox.py identify
  python fw/tools/upbox.py list                      every setting with its value and limits
  python fw/tools/upbox.py get box.name
  python fw/tools/upbox.py set box.name "Shed 1"     add --save to keep it
  python fw/tools/upbox.py save
  python fw/tools/upbox.py raw :33#
  python fw/tools/upbox.py profile save "Esprit 100.upbox.json"    the Rig Profile of the box into a file
  python fw/tools/upbox.py profile diff "Esprit 100.upbox.json"    what a load would change
  python fw/tools/upbox.py profile load "Esprit 100.upbox.json"    shows that, asks, then loads

--port COM5 picks the port; without it the only box found is used. --port socket://127.0.0.1:8732 is the simulator.
"""
import argparse
import sys
import time
from dataclasses import replace
from pathlib import Path

import serial
from serial.tools import list_ports

import rig_profile
from rig_profile import ProfileError, RigProfile

SUFFIX = ".upbox.json"
USB_ID = (0x1209, 0x0001)  # shared with the sister devices: only `:32#` tells them apart
PROTOCOL = 1
ERRORS = {4: "EEPROM", 7: "bad parameter", 8: "busy", 10: "unknown command", 11: "bad format",
          16: "not identified", 17: "position not trusted", 18: "protected", 19: "not available", 20: "profile refused",
          21: "clear the fault first", 22: "conflicts with another setting", 23: "the move would heat the box too much"}


class UpBoxError(Exception):
    pass


class UpBox:
    def __init__(self, port, identify=True):
        # DTR and RTS are set before the port opens: a change later locks the session again.
        self.serial = serial.serial_for_url(port, 115200, timeout=0.05, write_timeout=1.0, do_not_open=True)
        self.serial.dtr = self.serial.rts = False
        self.serial.open()
        time.sleep(0.1)  # an answer meant for the Host before us may still be on its way
        self.serial.reset_input_buffer()
        self.identity = None
        if identify:
            try:
                self.identify()
            except UpBoxError:
                self.close()
                raise

    def __enter__(self):
        return self

    def __exit__(self, *_):
        self.close()

    def close(self):
        self.serial.close()

    def ask(self, command, timeout=1.0):
        """Send one command and return the answer without its '#'. ERR answers are returned, not raised."""
        self.serial.write(command.encode("latin-1"))
        return self.read_answer(timeout, command)

    def read_answer(self, timeout=1.0, command=""):
        answer, end = b"", time.monotonic() + timeout
        while not answer.endswith(b"#"):
            if time.monotonic() > end:
                raise UpBoxError(f"{command} was not answered within {timeout} s (got {answer!r})")
            answer += self.serial.read(1)
        return answer[:-1].decode("ascii", "replace")

    def do(self, command, timeout=1.0):
        answer = self.ask(command, timeout)
        if answer.startswith("ERR,"):
            code = int(answer[4:])
            raise UpBoxError(f"{command} refused: {answer} ({ERRORS.get(code, 'see PROTOCOL section 8')})")
        return answer

    def identify(self):
        fields = self.do(":32#").split(",")
        if fields[0] != "UPBOX" or len(fields) < 6:
            raise UpBoxError(f"not an UpBox: {fields}")
        if fields[1] == "BRINGUP" or int(fields[3]) != PROTOCOL:
            raise UpBoxError(f"firmware not supported by this tool: {fields}")
        self.identity = dict(zip(("name", "model", "firmware", "protocol", "serial", "caps"), fields))
        return self.identity

    def settings(self):
        count = int(self.do(":50#").split(",")[1])
        names = ("key", "scope", "type", "min", "max", "default")
        return [dict(zip(names, self.do(f":53,{i}#").split(","))) for i in range(count)]

    def active_profile(self):
        fields = self.do(":57#").split(",")
        return dict(zip(("name", "revision", "crc", "modified", "saved"), fields[1:]))

    def profile_settings(self, known):
        """The running Rig Profile settings, checked with the CRC of the box."""
        values = {key: self.do(f":51,{key}#") for key in rig_profile.profile_keys(known)}
        settings = rig_profile.from_box(known, values)
        crc, of_box = rig_profile.crc(settings, known), self.active_profile()["crc"]
        if crc != of_box:
            raise UpBoxError(f"the settings read have the CRC {crc}, the box says {of_box}: try again")
        return settings

    def load_profile(self, profile, known):
        """Loads it completely or not at all. Settings that the box does not know are left out."""
        keys = rig_profile.profile_keys(known)
        try:
            self.do(f":54,{profile.name},{profile.revision}#")
            for key, value in sorted(profile.settings.items()):
                if key in keys:
                    self.do(f":52,{key},{value}#")
        except BaseException:  # Ctrl+C too
            self.drop_load()
            raise

        command = f":55,{rig_profile.crc(profile.settings, known)}#"
        try:
            answer = self.ask(command, 3)
        except (UpBoxError, serial.SerialException, KeyboardInterrupt) as e:
            raise UpBoxError("the box did not confirm the load. It has the old profile or the whole new one: "
                             "`profile diff` tells which") from e
        if answer != "OK":
            key = self.ask(":58#") if answer == "ERR,20" else ""
            self.drop_load()
            raise UpBoxError(f"the box refused the profile and keeps the old one: {answer}"
                             + (f", {key} contradicts another setting" if key else
                                f" ({ERRORS.get(int(answer[4:]), 'see PROTOCOL section 8')})"))

    def drop_load(self):
        try:
            self.serial.write(b":56#")
            self.serial.flush()
        except serial.SerialException:
            pass  # the box drops the load itself when the next Host connects


def find_ports():
    return [p for p in list_ports.comports() if (p.vid, p.pid) == USB_ID]


def confirm(question, yes):
    if yes:
        return True
    try:
        return input(f"{question} [y/N] ").strip().lower() in ("y", "yes")
    except EOFError:  # nobody is there to answer
        print()
        return False


def show_differences(rows, before, after):
    def text(value):
        return "(not there)" if value is None else value or '""'

    if rows:
        print(f"  {'':<22}{before:<17}{after}")
    for key, old, new in rows:
        print(f"  {key:<22}{text(old):<17}{text(new)}")


def compare_with_box(box, profile):
    """Prints what a load would change. Returns the settings of the firmware, and whether anything would."""
    known = box.settings()
    problems, missing, unknown = profile.check(known)
    if problems:
        raise ProfileError("this box cannot take the profile:\n  " + "\n  ".join(problems))
    running, active = box.profile_settings(known), box.active_profile()
    loadable = {k: v for k, v in profile.settings.items() if k not in unknown}
    rows = rig_profile.differences(running, loadable, known)

    print(f"file: {profile.name}, revision {profile.revision}")
    print(f"box:  {active['name'] + ', revision ' + active['revision'] if active['name'] else 'no profile loaded'}"
          + (", changed since it was loaded" if active["modified"] == "1" else "")
          + (", not saved to the box" if active["saved"] == "0" else ""))
    show_differences(rows, "box", "file")
    print(f"{len(rows)} settings differ")
    if missing:
        print(f"not in the file, the default counts: {', '.join(missing)}")
    if unknown:
        print(f"not known to this firmware, would be left out: {', '.join(unknown)}")
    same = (active["name"], active["revision"], active["modified"], active["saved"]) == (
        profile.name, str(profile.revision), "0", "1")
    return known, bool(rows) or not same, rows, unknown


def profile_save(box, a):
    path = Path(a.file)
    if not path.name.endswith(SUFFIX) or path.name == SUFFIX:
        raise ProfileError(f"{path.name}: a Rig Profile file is named <something>{SUFFIX}")
    old = rig_profile.read(path) if path.exists() else None
    known = box.settings()
    settings = box.profile_settings(known)
    if old:
        # name, notes, host and settings of newer firmware stay as they are in the file
        new = old.with_settings(settings, known)
        if a.name:
            new = replace(new, name=a.name)
        if new.to_bytes() == old.to_bytes():
            print(f"{path} already has these settings, revision {old.revision}")
            return
        if new.name != old.name:
            print(f"name: {old.name} becomes {new.name}")
        show_differences(rig_profile.differences(old.settings, new.settings, known), "file", "box")
        if not confirm(f"Replace {old.name}, revision {old.revision}, in {path}?", a.yes):
            raise UpBoxError("not saved, the file is as it was")
    else:
        active = box.active_profile()
        name = a.name or active["name"] or path.name[:-len(SUFFIX)]
        # a copy of the profile in the box keeps its revision, so a load of the file names the same one
        revision = int(active["revision"]) + int(active["modified"]) if name == active["name"] else 1
        try:
            new = RigProfile(name, revision, "", settings, {})
        except ProfileError as e:
            raise ProfileError(f"{e}. Choose one with --name") from None
    rig_profile.write(path, new)
    print(f"saved {new.name}, revision {new.revision}, CRC {rig_profile.crc(settings, known)}, to {path}")


def profile_load(box, a):
    profile = rig_profile.read(a.file)
    known, changes, _, unknown = compare_with_box(box, profile)
    if not changes:
        print("the box has this profile already")
        return
    if not confirm("Load it without the settings this firmware does not know?" if unknown else "Load it into the box?", a.yes):
        raise UpBoxError("not loaded, the box is as it was")
    box.load_profile(profile, known)
    active = box.active_profile()
    print(f"loaded {active['name']}, revision {active['revision']}, CRC {active['crc']}")


def profile_diff(box, a):
    _, _, rows, unknown = compare_with_box(box, rig_profile.read(a.file))
    if rows or unknown:
        sys.exit(1)


def main():
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--port")
    sub = ap.add_subparsers(dest="action", required=True)
    for name in ("identify", "list", "save"):
        sub.add_parser(name)
    sub.add_parser("get").add_argument("key")
    p = sub.add_parser("set")
    p.add_argument("key")
    p.add_argument("value")
    p.add_argument("--save", action="store_true")
    sub.add_parser("raw").add_argument("command")
    profile = sub.add_parser("profile", help="Rig Profile files (docs/PROFILES.md)").add_subparsers(dest="what", required=True)
    for name, text in (("save", "write the running settings to a file"), ("load", "show the changes, ask, and load the file"),
                       ("diff", "compare the box with a file; ends with 0 only if the settings are the same")):
        p = profile.add_parser(name, help=text)
        p.add_argument("file", help=f"<something>{SUFFIX}")
        if name != "diff":
            p.add_argument("--yes", action="store_true", help="do not ask")
        if name == "save":
            p.add_argument("--name", help="name of the profile, 1 to 24 characters. Without it: that of the file, or of the "
                                          "profile in the box, or the file name")
    a = ap.parse_args()

    port = a.port
    if not port:
        ports = [p.device for p in find_ports()]
        if len(ports) != 1:
            raise UpBoxError(f"{len(ports)} matching ports {ports}: pick one with --port")
        port = ports[0]
    with UpBox(port) as box:
        if a.action == "identify":
            print(", ".join(f"{k} {v}" for k, v in box.identity.items()))
        elif a.action == "list":
            for s in box.settings():
                print(f"{s['key']:<22}{box.do(':51,' + s['key'] + '#'):<17}{s['scope']} {s['type']}"
                      f"  {s['min']}..{s['max']}  default {s['default'] or '-'}")
        elif a.action == "get":
            print(box.do(f":51,{a.key}#"))
        elif a.action == "set":
            box.do(f":52,{a.key},{a.value}#")
            if a.save:
                box.do(":23#", 3)
        elif a.action == "save":
            box.do(":23#", 3)
        elif a.action == "profile":
            {"save": profile_save, "load": profile_load, "diff": profile_diff}[a.what](box, a)
        else:
            print(box.ask(a.command, 3))


if __name__ == "__main__":
    sys.stdout.reconfigure(errors="backslashreplace")  # a file name may hold what a Windows console cannot show
    try:
        main()
    except (UpBoxError, ProfileError, OSError) as e:  # a SerialException is an OSError
        sys.exit(f"FAIL: {e}")
    except KeyboardInterrupt:
        sys.exit("FAIL: interrupted")

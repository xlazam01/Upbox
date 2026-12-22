# SPDX-License-Identifier: GPL-3.0-or-later
"""Talk to an UpBox over USB, or to the simulator (docs/PROTOCOL.md). Needs pyserial.

  python fw/tools/upbox.py identify
  python fw/tools/upbox.py list                      every setting with its value and limits
  python fw/tools/upbox.py get box.name
  python fw/tools/upbox.py set box.name "Shed 1"     add --save to keep it
  python fw/tools/upbox.py save
  python fw/tools/upbox.py raw :33#

--port COM5 picks the port; without it the only box found is used. --port socket://127.0.0.1:8732 is the simulator.
"""
import argparse
import sys
import time

import serial
from serial.tools import list_ports

USB_ID = (0x1209, 0x0001)  # shared with the sister devices: only `:32#` tells them apart
PROTOCOL = 1
ERRORS = {4: "EEPROM", 7: "bad parameter", 8: "busy", 10: "unknown command", 11: "bad format",
          16: "not identified", 18: "protected", 19: "not available", 22: "conflicts with another setting"}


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


def find_ports():
    return [p for p in list_ports.comports() if (p.vid, p.pid) == USB_ID]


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
        else:
            print(box.ask(a.command, 3))


if __name__ == "__main__":
    try:
        main()
    except (UpBoxError, serial.SerialException) as e:
        sys.exit(f"FAIL: {e}")

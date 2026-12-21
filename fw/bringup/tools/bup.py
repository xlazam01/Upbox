"""Send commands to the UpBox bring-up console and print the replies.

  python -I fw\\bringup\\tools\\bup.py COM5 "clk" "i2c scan" "adc"
  python -I fw\\bringup\\tools\\bup.py COM5 --echo 1048576      (test 3.10: 1 MB echo, reports errors)

The port is opened with DTR/RTS false and never reconfigured while open (as dfu_flash.py does).
"""
import argparse
import os
import sys
import time

import serial


def open_port(port):
    s = serial.Serial()
    s.port, s.baudrate, s.timeout, s.write_timeout = port, 115200, 0.2, 2.0
    s.dtr, s.rts = False, False
    s.open()
    time.sleep(0.1)
    s.reset_input_buffer()
    return s


def run(s, line, timeout):
    s.write((line + "\r").encode("ascii"))
    end, buf = time.time() + timeout, b""
    while time.time() < end:
        buf += s.read(4096)
        if buf.endswith(b"> "):
            break
    text = buf.decode("ascii", errors="replace")
    # drop the echoed command line and the trailing prompt
    text = text.split("\r\n", 1)[1] if "\r\n" in text else text
    return text[:-2] if text.endswith("> ") else text


def echo_test(s, n):
    s.write(f"echo {n}\r".encode())
    hdr = b""
    end = time.time() + 2
    while b"ECHO " not in hdr or not hdr.endswith(b"\r\n"):
        hdr += s.read(1)
        if time.time() > end:
            sys.exit(f"no ECHO header: {hdr!r}")
    data = os.urandom(n)
    got = bytearray()
    t0 = time.time()
    chunk = 512
    for i in range(0, n, chunk):
        s.write(data[i:i + chunk])
        got += s.read(s.in_waiting or 0)
    end = time.time() + 10
    while len(got) < n and time.time() < end:
        got += s.read(max(1, s.in_waiting))
    dt = time.time() - t0
    errors = sum(1 for a, b in zip(data, got) if a != b) + abs(n - len(got[:n]))
    tail = s.read(64)
    print(f"echo {n} bytes in {dt:.2f} s ({n / dt / 1024:.0f} KiB/s each way): "
          f"{len(got[:n])} received, {errors} errors -> {'PASS' if errors == 0 else 'FAIL'}")
    print("tail:", repr((bytes(got[n:]) + tail).decode("ascii", "replace").strip()))


def main():
    sys.stdout.reconfigure(encoding="utf-8", errors="replace")
    ap = argparse.ArgumentParser()
    ap.add_argument("port")
    ap.add_argument("commands", nargs="*")
    ap.add_argument("--timeout", type=float, default=3.0)
    ap.add_argument("--echo", type=int, help="run the raw echo test with this many bytes")
    a = ap.parse_args()
    s = open_port(a.port)
    try:
        if a.echo:
            echo_test(s, a.echo)
        for c in a.commands:
            print(f"> {c}")
            try:
                print(run(s, c, a.timeout), end="")
            except serial.SerialException:
                print("(port closed by the board)")   # expected after dfu / :31#
                return
    finally:
        try:
            s.close()
        except serial.SerialException:
            pass


if __name__ == "__main__":
    main()

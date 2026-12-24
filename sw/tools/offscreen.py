"""Run a command on a Windows desktop of its own, so that its windows never show up or take the keyboard focus.

  python sw/tools/offscreen.py [--shot FILE.png [--after SECONDS]] [--limit SECONDS] -- COMMAND [ARGUMENT ...]

The command and everything it starts live on that desktop. To drive a window with UI Automation, run the whole
script here, the one that starts the program and drives it: a script on the normal desktop cannot see these windows.
Real mouse and keyboard input (SendInput, SendKeys) does not reach them.

--shot saves a picture of the largest window after --after seconds (default 5) and then stops the command.
Without it the exit code is that of the command. After --limit seconds (default 300) the command is stopped with
exit code 124: nobody can close a window that waits for an answer here. All processes it started are ended together with it."""
import argparse
import ctypes
import struct
import subprocess
import sys
import threading
import time
import zlib
from ctypes import wintypes as w

k32 = ctypes.WinDLL("kernel32", use_last_error=True)
u32 = ctypes.WinDLL("user32", use_last_error=True)
gdi = ctypes.WinDLL("gdi32", use_last_error=True)

CREATE_SUSPENDED = 0x4
STARTF_USESTDHANDLES = 0x100
GENERIC_ALL = 0x10000000
KILL_ON_JOB_CLOSE = 0x2000
EXTENDED_LIMITS = 9
HANDLE_FLAG_INHERIT = 1
PW_RENDERFULLCONTENT = 2


class StartupInfo(ctypes.Structure):
    _fields_ = [("cb", w.DWORD), ("reserved", w.LPWSTR), ("desktop", w.LPWSTR), ("title", w.LPWSTR),
                ("numbers", w.DWORD * 7), ("flags", w.DWORD), ("show", w.WORD), ("cb2", w.WORD),
                ("reserved2", ctypes.c_void_p), ("stdin", w.HANDLE), ("stdout", w.HANDLE), ("stderr", w.HANDLE)]


class ProcessInfo(ctypes.Structure):
    _fields_ = [("process", w.HANDLE), ("thread", w.HANDLE), ("pid", w.DWORD), ("tid", w.DWORD)]


class JobLimits(ctypes.Structure):
    _fields_ = [("times", ctypes.c_int64 * 2), ("flags", w.DWORD), ("min_set", ctypes.c_size_t),
                ("max_set", ctypes.c_size_t), ("active", w.DWORD), ("affinity", ctypes.c_size_t),
                ("priority", w.DWORD), ("scheduling", w.DWORD), ("io", ctypes.c_uint64 * 6),
                ("memory", ctypes.c_size_t * 4)]


ENUM = ctypes.WINFUNCTYPE(w.BOOL, w.HWND, w.LPARAM)

for library, name, result, arguments in [
    (u32, "CreateDesktopW", w.HANDLE, [w.LPCWSTR, w.LPCWSTR, ctypes.c_void_p, w.DWORD, w.DWORD, ctypes.c_void_p]),
    (u32, "CloseDesktop", w.BOOL, [w.HANDLE]),
    (u32, "SetThreadDesktop", w.BOOL, [w.HANDLE]),
    (u32, "EnumDesktopWindows", w.BOOL, [w.HANDLE, ENUM, w.LPARAM]),
    (u32, "IsWindowVisible", w.BOOL, [w.HWND]),
    (u32, "GetWindowRect", w.BOOL, [w.HWND, ctypes.POINTER(w.RECT)]),
    (u32, "GetDC", w.HDC, [w.HWND]),
    (u32, "ReleaseDC", ctypes.c_int, [w.HWND, w.HDC]),
    (u32, "PrintWindow", w.BOOL, [w.HWND, w.HDC, w.UINT]),
    (gdi, "CreateCompatibleDC", w.HDC, [w.HDC]),
    (gdi, "CreateCompatibleBitmap", w.HBITMAP, [w.HDC, ctypes.c_int, ctypes.c_int]),
    (gdi, "SelectObject", w.HGDIOBJ, [w.HDC, w.HGDIOBJ]),
    (gdi, "DeleteObject", w.BOOL, [w.HGDIOBJ]),
    (gdi, "DeleteDC", w.BOOL, [w.HDC]),
    (gdi, "GetDIBits", ctypes.c_int, [w.HDC, w.HBITMAP, w.UINT, w.UINT, ctypes.c_void_p, ctypes.c_void_p, w.UINT]),
    (k32, "CreateJobObjectW", w.HANDLE, [ctypes.c_void_p, w.LPCWSTR]),
    (k32, "SetInformationJobObject", w.BOOL, [w.HANDLE, ctypes.c_int, ctypes.c_void_p, w.DWORD]),
    (k32, "AssignProcessToJobObject", w.BOOL, [w.HANDLE, w.HANDLE]),
    (k32, "CreateProcessW", w.BOOL, [w.LPCWSTR, w.LPWSTR, ctypes.c_void_p, ctypes.c_void_p, w.BOOL, w.DWORD,
                                     ctypes.c_void_p, w.LPCWSTR, ctypes.c_void_p, ctypes.c_void_p]),
    (k32, "ResumeThread", w.DWORD, [w.HANDLE]),
    (k32, "TerminateProcess", w.BOOL, [w.HANDLE, w.UINT]),
    (k32, "WaitForSingleObject", w.DWORD, [w.HANDLE, w.DWORD]),
    (k32, "GetExitCodeProcess", w.BOOL, [w.HANDLE, ctypes.POINTER(w.DWORD)]),
    (k32, "GetStdHandle", w.HANDLE, [w.DWORD]),
    (k32, "SetHandleInformation", w.BOOL, [w.HANDLE, w.DWORD, w.DWORD]),
    (k32, "CloseHandle", w.BOOL, [w.HANDLE]),
]:
    function = getattr(library, name)
    function.restype, function.argtypes = result, arguments


def check(value):
    if not value:
        raise ctypes.WinError(ctypes.get_last_error())
    return value


def png(path, width, height, bgra):
    rgb = bytearray(width * height * 3)
    rgb[0::3], rgb[1::3], rgb[2::3] = bgra[2::4], bgra[1::4], bgra[0::4]
    rows = b"".join(b"\0" + bytes(rgb[y * width * 3:(y + 1) * width * 3]) for y in range(height))

    def chunk(kind, data):
        return struct.pack(">I", len(data)) + kind + data + struct.pack(">I", zlib.crc32(kind + data))

    with open(path, "wb") as f:
        f.write(b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0))
                + chunk(b"IDAT", zlib.compress(rows, 6)) + chunk(b"IEND", b""))


def shot(desktop, path):
    """Save the largest visible window of the desktop. Runs in a thread that owns no window."""
    check(u32.SetThreadDesktop(desktop))
    u32.SetThreadDpiAwarenessContext(ctypes.c_void_p(-4))  # real pixels, or a scaled screen cuts the picture off
    sizes = {}

    def visit(window, _):
        r = w.RECT()
        if u32.IsWindowVisible(window) and u32.GetWindowRect(window, ctypes.byref(r)):
            sizes[window] = (r.right - r.left, r.bottom - r.top)
        return True

    u32.EnumDesktopWindows(desktop, ENUM(visit), 0)
    window = max(sizes, key=lambda x: sizes[x][0] * sizes[x][1], default=None)
    if window is None or 0 in sizes[window]:
        return "no window to take a picture of"
    width, height = sizes[window]
    screen = u32.GetDC(None)
    dc, bitmap = gdi.CreateCompatibleDC(screen), gdi.CreateCompatibleBitmap(screen, width, height)
    old = gdi.SelectObject(dc, bitmap)
    drawn = u32.PrintWindow(window, dc, PW_RENDERFULLCONTENT)
    gdi.SelectObject(dc, old)
    header = struct.pack("<IiiHHIIiiII", 40, width, -height, 1, 32, 0, 0, 0, 0, 0, 0)
    pixels = ctypes.create_string_buffer(width * height * 4)
    lines = gdi.GetDIBits(dc, bitmap, 0, height, pixels, ctypes.create_string_buffer(header, 44), 0)
    gdi.DeleteObject(bitmap)
    gdi.DeleteDC(dc)
    u32.ReleaseDC(None, screen)
    if not drawn or lines != height:
        return "the window could not be drawn"
    if not any(pixels.raw[i::4].strip(b"\0") for i in range(3)):
        return "the window is black: it had not drawn itself yet"
    png(path, width, height, pixels.raw)
    print(f"saved {path}, {width} x {height}")
    return None


def run(command, picture=None, after=5.0, limit=300.0):
    name = f"UpBoxTest-{k32.GetCurrentProcessId()}"
    desktop = check(u32.CreateDesktopW(name, None, None, 0, GENERIC_ALL, None))
    job = check(k32.CreateJobObjectW(None, None))
    limits = JobLimits(flags=KILL_ON_JOB_CLOSE)
    check(k32.SetInformationJobObject(job, EXTENDED_LIMITS, ctypes.byref(limits), ctypes.sizeof(limits)))

    start = StartupInfo(cb=ctypes.sizeof(StartupInfo), desktop=name, flags=STARTF_USESTDHANDLES)
    start.stdin, start.stdout, start.stderr = (k32.GetStdHandle(w.DWORD(-n).value) for n in (10, 11, 12))
    for handle in (start.stdin, start.stdout, start.stderr):
        if handle:
            k32.SetHandleInformation(handle, HANDLE_FLAG_INHERIT, HANDLE_FLAG_INHERIT)
    process = ProcessInfo()
    line = ctypes.create_unicode_buffer(subprocess.list2cmdline(command))
    sys.stdout.flush()
    try:
        check(k32.CreateProcessW(None, line, None, None, True, CREATE_SUSPENDED, None, None,
                                 ctypes.byref(start), ctypes.byref(process)))
        if not k32.AssignProcessToJobObject(job, process.process):
            error = ctypes.WinError(ctypes.get_last_error())
            k32.TerminateProcess(process.process, 1)
            raise error
        k32.ResumeThread(process.thread)
        begin = time.monotonic()
        while k32.WaitForSingleObject(process.process, 100):  # short waits, so that Ctrl+C works
            if picture and time.monotonic() >= begin + after:
                problems = []
                thread = threading.Thread(target=lambda: problems.append(shot(desktop, picture)))
                thread.start()
                thread.join()
                problem = problems[0] if problems else "the picture failed"
                if problem:
                    print(problem, file=sys.stderr)
                return 1 if problem else 0
            if time.monotonic() >= begin + limit:
                print(f"stopped after {limit:g} s", file=sys.stderr)
                return 124
        code = w.DWORD()
        k32.GetExitCodeProcess(process.process, ctypes.byref(code))
        if picture:
            print(f"the command ended by itself with {code.value}, before the picture", file=sys.stderr)
            return 1
        return code.value
    finally:
        k32.CloseHandle(job)
        for handle in (process.thread, process.process):
            if handle:
                k32.CloseHandle(handle)
        u32.CloseDesktop(desktop)


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("--shot", metavar="FILE.png")
    parser.add_argument("--after", type=float, default=5.0, metavar="SECONDS")
    parser.add_argument("--limit", type=float, default=300.0, metavar="SECONDS")
    parser.add_argument("command", nargs="+")
    a = parser.parse_args()
    sys.exit(run(a.command, a.shot, a.after, a.limit))

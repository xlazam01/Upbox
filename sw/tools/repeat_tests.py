# SPDX-License-Identifier: GPL-3.0-or-later
"""Run a test project several times on one processor core, to find tests that pass only when the timing is right.

    python sw/tools/repeat_tests.py PROJECT [--filter NAME] [--times 5] [--cores 1] [--first-core 0] [-f net48]

PROJECT is a test project that is already built. Leave --filter out where you can: tests that run at the same time
disturb each other, and a test alone may never fail. One core is the hard case: the thread pool then starts with one thread,
as on a small CI runner. Prints every run that failed; the exit code is 1 when at least one did."""
import argparse
import os
import re
import subprocess
import sys


def pin(first, cores):
    """The test processes inherit this."""
    if os.name == "nt":
        import ctypes
        kernel = ctypes.WinDLL("kernel32", use_last_error=True)
        kernel.GetCurrentProcess.restype = ctypes.c_void_p
        kernel.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
        if not kernel.SetProcessAffinityMask(kernel.GetCurrentProcess(), ((1 << cores) - 1) << first):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        os.sched_setaffinity(0, sorted(os.sched_getaffinity(0))[first:first + cores])


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project")
    parser.add_argument("--filter", help="part of the full test name, as for dotnet test")
    parser.add_argument("--times", type=int, default=5)
    parser.add_argument("--cores", type=int, default=1)
    parser.add_argument("--first-core", type=int, default=0, help="number of the first core to use, from 0")
    parser.add_argument("-f", "--framework")
    options = parser.parse_args()
    pin(options.first_core, options.cores)
    # A failure text can hold arrows, which the Windows console code page does not have.
    sys.stdout.reconfigure(errors="replace")
    command = ["dotnet", "test", options.project, "--no-build", "--nologo"]
    if options.filter:
        command += ["--filter", options.filter]
    if options.framework:
        command += ["-f", options.framework]
    failed = 0
    for run in range(1, options.times + 1):
        result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                                encoding="utf-8", errors="replace",
                                env={**os.environ, "DOTNET_CLI_UI_LANGUAGE": "en"})
        counts = re.search(r"Failed:\s*(\d+), Passed:\s*(\d+), Skipped:\s*(\d+)", result.stdout)
        if not counts or counts[1] == counts[2] == "0":
            print(result.stdout)
            sys.exit("no test ran: is the project built, and does the filter match?")
        if result.returncode:
            failed += 1
            print(f"--- run {run} failed\n{result.stdout}", flush=True)
        else:
            print(f"run {run}: {counts[2]} passed, {counts[3]} skipped", flush=True)
    print(f"{failed} of {options.times} runs failed")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()

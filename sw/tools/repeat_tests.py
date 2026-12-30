# SPDX-License-Identifier: GPL-3.0-or-later
"""Run a test project several times on one processor core, to find tests that pass only when the timing is right.

    python sw/tools/repeat_tests.py PROJECT [--filter NAME] [--times 5] [--cores 1] [--first-core 0] [-f net48]
    python sw/tools/repeat_tests.py PROJECT --processes 8 [--times 20] [--first-core 4]

PROJECT is a test project that is already built. Leave --filter out where you can: tests that run at the same time
disturb each other, and a test alone may never fail. One core is the hard case: the thread pool then starts with one thread,
as on a small CI runner. Prints every run that failed; the exit code is 1 when at least one did.

--processes splits each run: the cases of the project are dealt out like cards, so that the cases of one slow test come
into different processes. All processes of a run start together, each on --cores cores of its own, from --first-core on.
When the cores run out, they are shared. The tests of the Control App mostly wait, so that costs little. A process needs
about 200 MB of memory. A run in which a listed case did not run, or ran twice, counts as failed.

A test that runs for longer than 10 minutes is ended and named, and its run counts as failed."""
import argparse
import os
import re
import subprocess
import sys
import tempfile
import time
import xml.etree.ElementTree as ElementTree
from collections import Counter
from pathlib import Path
from xml.sax.saxutils import escape

HANG = ["--blame-hang-timeout", "10m", "--blame-hang-dump-type", "none"]
TRX = "{http://microsoft.com/schemas/VisualStudio/TeamTest/2010}"


def windows_kernel():
    import ctypes
    kernel = ctypes.WinDLL("kernel32", use_last_error=True)
    kernel.GetCurrentProcess.restype = ctypes.c_void_p
    kernel.SetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.c_size_t]
    kernel.GetProcessAffinityMask.argtypes = [ctypes.c_void_p, ctypes.POINTER(ctypes.c_size_t), ctypes.POINTER(ctypes.c_size_t)]
    return ctypes, kernel


def usable_cores():
    """Those that this program was started with."""
    if os.name != "nt":
        return sorted(os.sched_getaffinity(0))
    ctypes, kernel = windows_kernel()
    own, system = ctypes.c_size_t(), ctypes.c_size_t()
    if not kernel.GetProcessAffinityMask(kernel.GetCurrentProcess(), ctypes.byref(own), ctypes.byref(system)):
        raise ctypes.WinError(ctypes.get_last_error())
    return [core for core in range(own.value.bit_length()) if own.value >> core & 1]


def pin(cores):
    """The test processes that are started from now on inherit this."""
    if os.name == "nt":
        ctypes, kernel = windows_kernel()
        if not kernel.SetProcessAffinityMask(kernel.GetCurrentProcess(), sum(1 << core for core in cores)):
            raise ctypes.WinError(ctypes.get_last_error())
    else:
        os.sched_setaffinity(0, cores)


def cores_of(process, options, usable):
    """The cores of one process of a run. They are shared when there are fewer than the processes want."""
    first = options.first_core + process * options.cores
    return sorted({usable[(first + i) % len(usable)] for i in range(options.cores)})


def base_command(options):
    command = ["dotnet", "test", options.project, "--no-build", "--nologo"]
    return command + (["-f", options.framework] if options.framework else [])


def environment():
    return {**os.environ, "DOTNET_CLI_UI_LANGUAGE": "en"}


def list_cases(options):
    """The display names of all cases, as `dotnet test` prints them."""
    command = base_command(options) + ["--list-tests"] + (["--filter", options.filter] if options.filter else [])
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, encoding="utf-8", errors="replace", env=environment())
    names = re.findall(r"^    (\S.*?)\r?$", result.stdout.partition("The following Tests are available:")[2], re.MULTILINE)
    if result.returncode or not names:
        print(result.stdout)
        sys.exit("no test found: is the project built, and does the filter match?")
    return names


def deal(names, count):
    """One list of names for each process. Names that a filter cannot tell apart stay together: it ignores the case."""
    same = {}
    for name in names:
        same.setdefault(name.casefold(), []).append(name)
    different = list(same.values())
    return [[name for group in part for name in group] for part in (different[i::count] for i in range(count)) if part]


def settings_for(names):
    """A file, because a command line is too short for all the names."""
    filters = "|".join("DisplayName=" + re.sub(r"([\\()&|=!~])", r"\\\1", name) for name in names)
    return ("<RunSettings><RunConfiguration><TestCaseFilter>" + escape(filters) +
            "</TestCaseFilter></RunConfiguration></RunSettings>")


def run_split(options, parts, listed, folder):
    """One run in several processes. Returns what went wrong, or an empty text, and one line about the run."""
    usable, running, started = usable_cores(), [], time.monotonic()
    for i, names in enumerate(parts):
        settings, trx, log = (folder / f"{i}{end}" for end in (".runsettings", ".trx", ".log"))
        settings.write_text(settings_for(names), encoding="utf-8")
        trx.unlink(missing_ok=True)
        if options.cores:
            pin(cores_of(i, options, usable))
        command = base_command(options) + HANG + ["--settings", str(settings), "--logger", "trx;LogFileName=" + trx.name, "--results-directory", str(folder)]
        with log.open("w", encoding="utf-8") as output:
            running.append((subprocess.Popen(command, stdout=output, stderr=subprocess.STDOUT, env=environment()), trx, log))
    if options.cores:
        pin(usable)

    problems, seen, skipped = [], [], 0
    for process, trx, log in running:
        code = process.wait()
        results = ElementTree.parse(trx).getroot().findall(f"{TRX}Results/{TRX}UnitTestResult") if trx.exists() else []
        seen += [r.get("testName") for r in results]
        skipped += sum(r.get("outcome") == "NotExecuted" for r in results)
        if code:
            problems.append(log.read_text(encoding="utf-8", errors="replace"))
    if sorted(seen) != sorted(listed):
        missing, extra = Counter(listed) - Counter(seen), Counter(seen) - Counter(listed)
        problems.append(f"{len(listed)} cases are listed and {len(seen)} ran.\nmissing: {sorted(missing.elements())}\ntoo many: {sorted(extra.elements())}")
    return "\n".join(problems), f"{len(seen) - skipped} passed, {skipped} skipped, {time.monotonic() - started:.0f} s in {len(parts)} processes, {len(usable)} cores usable"


def run_whole(options, folder):
    """One run in one process."""
    command = base_command(options) + HANG + ["--results-directory", str(folder)] + (["--filter", options.filter] if options.filter else [])
    result = subprocess.run(command, stdout=subprocess.PIPE, stderr=subprocess.STDOUT, text=True,
                            encoding="utf-8", errors="replace", env=environment())
    counts = re.search(r"Failed:\s*(\d+), Passed:\s*(\d+), Skipped:\s*(\d+)", result.stdout)
    if not counts or counts[1] == counts[2] == "0":
        print(result.stdout)
        sys.exit("no test ran: is the project built, and does the filter match?")
    return result.stdout if result.returncode else "", f"{counts[2]} passed, {counts[3]} skipped"


def main():
    parser = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    parser.add_argument("project")
    parser.add_argument("--filter", help="part of the full test name, as for dotnet test")
    parser.add_argument("--times", type=int, default=5)
    parser.add_argument("--processes", type=int, default=1, help="split each run over so many processes")
    parser.add_argument("--cores", type=int, default=1, help="for each process; 0 leaves the choice to the system")
    parser.add_argument("--first-core", type=int, default=0, help="number of the first core to use, from 0")
    parser.add_argument("-f", "--framework")
    options = parser.parse_args()
    # A failure text can hold arrows, which the Windows console code page does not have.
    sys.stdout.reconfigure(errors="replace")
    listed = list_cases(options) if options.processes > 1 else []
    failed = 0
    with tempfile.TemporaryDirectory(prefix="upbox-tests-") as folder:
        if options.processes == 1 and options.cores:
            pin(cores_of(0, options, usable_cores()))
        for run in range(1, options.times + 1):
            problem, line = run_split(options, deal(listed, options.processes), listed, Path(folder)) if listed else run_whole(options, Path(folder))
            failed += bool(problem)
            print(f"--- run {run} failed\n{problem}" if problem else f"run {run}: {line}", flush=True)
    print(f"{failed} of {options.times} runs failed")
    sys.exit(bool(failed))


if __name__ == "__main__":
    main()

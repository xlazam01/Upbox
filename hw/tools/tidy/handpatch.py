"""Hand board change history (#262): every change to hw/base_unit_hand/base_unit_unlocked.kicad_pcb is one entry in
hw/base_unit_hand/patches/applied.toml, and every scripted change is a numbered patch in that folder.

    python hw/tools/tidy/handpatch.py new SLUG                 # next-numbered patch file from the template
    python hw/tools/tidy/handpatch.py apply FILE [ARGS] [--write]
        runs FILE (a patch, or a tool from hw/tools) with KiCad's python on a scratch copy of the board, refills,
        prints the DRC change by type; --write copies the board back and adds the entry
    python hw/tools/tidy/handpatch.py manual "SUMMARY"         # entry for a hand-routing session in KiCad
    python hw/tools/tidy/handpatch.py check [--base REF]       # CI: the folder and the log agree; with --base, a
                                                               # change to the board since REF must add an entry

`apply` and `manual` run with any python 3.11+; the patch itself runs with KiCad's python (KICAD_PYTHON, or the
KiCad 10 install). Standard library only.
"""
import argparse
import datetime
import json
import os
import pathlib
import re
import shutil
import subprocess
import sys
import tempfile
import tomllib

HW = pathlib.Path(__file__).resolve().parents[2]
REPO = HW.parent
HAND = HW / "base_unit_hand"
BOARD = HAND / "base_unit_unlocked.kicad_pcb"
PATCHES = HAND / "patches"
LOG = PATCHES / "applied.toml"
TIDY = HW / "tools" / "tidy"
KINDS = {"patch", "script", "tool", "manual"}
PATCH_NAME = re.compile(r"^(\d{3})_[a-z0-9_]+\.py$")

TEMPLATE = '''"""{n:03d}: <what this changes on the hand board, and what it leaves alone>.

    python hw/tools/tidy/handpatch.py apply hw/base_unit_hand/patches/{name} [--write]

Idempotent: applied() says whether the change is already on the board, and then the patch does nothing.
"""
import os
import sys

import pcbnew

sys.path.insert(0, os.path.join(os.path.dirname(os.path.abspath(__file__)), "..", "..", "tools", "tidy"))
import handlib  # noqa: E402,F401  free_spot, crosses, body


def applied(board):
    """True when the change is already on the board."""
    raise NotImplementedError


def change(board):
    raise NotImplementedError


def main(path):
    board = pcbnew.LoadBoard(path)
    if applied(board):
        print("already applied: nothing to do")
        return 0
    change(board)
    pcbnew.SaveBoard(path, board)   # path is the scratch copy handpatch.py gives
    return 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1]))
'''


# ---------------------------------------------------------------- log

def load(log=None):
    with open(log or LOG, "rb") as f:
        return tomllib.load(f).get("entry", [])


def problems(log=None, folder=None, repo=None):
    """Everything wrong with the log and the folder, as a list of strings."""
    log, folder, repo = log or LOG, folder or PATCHES, repo or REPO
    out = []
    try:
        entries = load(log)
    except (OSError, tomllib.TOMLDecodeError) as e:
        return [f"{log.name}: {e}"]
    for i, e in enumerate(entries, 1):
        where = f"entry {e.get('n', '?')}"
        if e.get("n") != i:
            out.append(f"{where}: numbers must run 1, 2, 3 … without gaps (expected {i})")
        if e.get("kind") not in KINDS:
            out.append(f"{where}: kind must be one of {sorted(KINDS)}")
        if not isinstance(e.get("date"), datetime.date):
            out.append(f"{where}: date must be a TOML date (YYYY-MM-DD)")
        if not str(e.get("summary", "")).strip():
            out.append(f"{where}: summary is empty")
        if "commit" not in e:
            out.append(f"{where}: commit is missing (\"\" until committed)")
        f = e.get("file")
        if e.get("kind") in ("patch", "script"):
            if not f or not (folder / f).exists():
                out.append(f"{where}: {f!r} is not in {folder.name}/")
            elif not f.startswith(f"{e['n']:03d}_"):
                out.append(f"{where}: {f} must start with {e['n']:03d}_")
        elif e.get("kind") == "tool":
            if not f or not (repo / f).exists():
                out.append(f"{where}: tool {f!r} does not exist")
    listed = {e.get("file") for e in entries if e.get("kind") in ("patch", "script")}
    for p in sorted(folder.glob("*.py")):
        if not PATCH_NAME.match(p.name):
            out.append(f"{p.name}: a patch is named NNN_slug.py")
        elif p.name not in listed:
            out.append(f"{p.name}: not in {log.name} (apply it with handpatch.py apply --write, or delete it)")
    return out


def next_n(log=None, folder=None):
    log, folder = log or LOG, folder or PATCHES
    nums = [e["n"] for e in load(log)] + [int(m.group(1)) for p in folder.glob("*.py") if (m := PATCH_NAME.match(p.name))]
    return max(nums, default=0) + 1


def q(s):
    return json.dumps(s, ensure_ascii=False)   # a TOML basic string is a JSON string for these values


def append(kind, summary, file=None, args=None, log=None):
    log = log or LOG
    n = next_n(log)
    lines = ["", "[[entry]]", f"n = {n}", f"date = {datetime.date.today().isoformat()}", 'commit = ""',
             f"kind = {q(kind)}"]
    if file:
        lines.append(f"file = {q(file)}")
    if args:
        lines.append(f"args = {q(' '.join(args))}")
    lines.append(f"summary = {q(summary)}")
    with open(log, "a", encoding="utf-8", newline="\n") as f:
        f.write("\n".join(lines) + "\n")
    return n


# ---------------------------------------------------------------- KiCad

def kicad_cli():
    for c in (os.environ.get("KICAD_CLI"), shutil.which("kicad-cli"), r"C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"):
        if c and (shutil.which(c) or pathlib.Path(c).exists()):
            return c
    sys.exit("kicad-cli not found (set KICAD_CLI)")


def kicad_python():
    for c in (os.environ.get("KICAD_PYTHON"), r"C:\Program Files\KiCad\10.0\bin\python.exe"):
        if c and pathlib.Path(c).exists():
            return c
    return sys.executable   # Linux: the system python has pcbnew


def drc_counts(board):
    out = board.with_suffix(".drc.json")
    subprocess.run([kicad_cli(), "pcb", "drc", "--schematic-parity", "--format", "json", "-o", str(out), str(board)],
                   check=True, capture_output=True)
    d = json.loads(out.read_text(encoding="utf-8"))
    counts = {}
    for g in ("violations", "unconnected_items", "schematic_parity"):
        for v in d.get(g, []):
            k = f"{v.get('severity', '?')} {v.get('type', g)}"
            counts[k] = counts.get(k, 0) + 1
    return counts


def locked():
    return (HAND / f"~{BOARD.name}.lck").exists()


def scratch_copy(tmp):
    """The board with everything DRC needs beside it: project, rules, schematics, library tables."""
    for p in HAND.iterdir():
        if p.is_file() and (p.suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru", ".kicad_sch")
                            or p.name in ("sym-lib-table", "fp-lib-table")):
            shutil.copy2(p, tmp / p.name)
    return tmp / BOARD.name


def apply(file, args, write, summary):
    file = pathlib.Path(file).resolve()
    if not file.exists():
        sys.exit(f"{file}: not found")
    in_folder = file.parent == PATCHES.resolve()
    if in_folder and not PATCH_NAME.match(file.name):
        sys.exit(f"{file.name}: a patch is named NNN_slug.py (handpatch.py new SLUG)")
    if in_folder and any(e.get("file") == file.name for e in load()):
        sys.exit(f"{file.name} is already in {LOG.name}: write a new patch instead of rerunning an old one")
    if locked():
        sys.exit("the PCB editor has the board open (~.lck beside it): close it first")
    with tempfile.TemporaryDirectory() as t:
        tmp = pathlib.Path(t)
        copy = scratch_copy(tmp)
        before = drc_counts(copy)
        r = subprocess.run([kicad_python(), "-I", str(file), str(copy), *args])
        if r.returncode:
            sys.exit(f"{file.name} exited with {r.returncode}: the board is unchanged")
        subprocess.run([kicad_cli(), "pcb", "drc", "--refill-zones", "--save-board", "-o", str(tmp / "refill.rpt"),
                        str(copy)], check=True, capture_output=True)
        after = drc_counts(copy)
        changed = {k: (before.get(k, 0), after.get(k, 0)) for k in sorted(set(before) | set(after))
                   if before.get(k, 0) != after.get(k, 0)}
        print("DRC change:" if changed else "DRC: no change")
        for k, (a, b) in changed.items():
            print(f"  {k}: {a} -> {b}")
        if not write:
            print("dry run: the board is unchanged (add --write to keep it)")
            return 0
        if locked():
            sys.exit("the PCB editor opened the board meanwhile: nothing written")
        shutil.copy2(copy, BOARD)
    kind = "patch" if in_folder else "tool"
    name = file.name if in_folder else file.relative_to(REPO).as_posix()
    n = append(kind, summary or first_line(file), name, args if kind == "tool" else None)
    print(f"board written, entry {n} added to {LOG.relative_to(REPO).as_posix()}")
    print("next: python hw/tools/ledger/ledger.py (after power copper: hw/tools/copper/run.py first), then commit")
    return 0


def first_line(file):
    text = file.read_text(encoding="utf-8")
    m = re.match(r'\s*(?:"""|\'\'\')\s*(.+)', text)
    return m.group(1).strip() if m else file.stem


# ---------------------------------------------------------------- commands

def cmd_check(base):
    out = problems()
    if base:
        names = subprocess.run(["git", "diff", "--name-only", f"{base}...HEAD"], cwd=REPO, check=True,
                               capture_output=True, text=True).stdout.split()
        board, log = BOARD.relative_to(REPO).as_posix(), LOG.relative_to(REPO).as_posix()
        if board in names and log not in names:
            out.append(f"{board} changed since {base} but {log} did not: add an entry "
                       "(handpatch.py manual \"...\" for hand routing, handpatch.py apply --write for a script)")
    for p in out:
        print(p)
    if not out:
        print(f"{LOG.relative_to(REPO).as_posix()}: {len(load())} entries, consistent")
    return 1 if out else 0


def cmd_new(slug):
    if not re.fullmatch(r"[a-z0-9_]+", slug):
        sys.exit("slug: lower case, digits and _ only")
    n = next_n()
    name = f"{n:03d}_{slug}.py"
    p = PATCHES / name
    p.write_text(TEMPLATE.format(n=n, name=name), encoding="utf-8", newline="\n")
    print(p.relative_to(REPO).as_posix())
    return 0


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    c = sub.add_parser("check")
    c.add_argument("--base")
    n = sub.add_parser("new")
    n.add_argument("slug")
    a = sub.add_parser("apply")
    a.add_argument("file")
    a.add_argument("--write", action="store_true")
    a.add_argument("--summary")
    m = sub.add_parser("manual")
    m.add_argument("summary")
    ns, rest = ap.parse_known_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if ns.cmd != "apply" and rest:
        ap.error(f"unrecognized arguments: {' '.join(rest)}")
    if ns.cmd == "check":
        return cmd_check(ns.base)
    if ns.cmd == "new":
        return cmd_new(ns.slug)
    if ns.cmd == "apply":
        return apply(ns.file, rest, ns.write, ns.summary)
    k = append("manual", ns.summary)
    print(f"entry {k} added: commit the board and {LOG.name} together")
    return 0


if __name__ == "__main__":
    sys.exit(main())

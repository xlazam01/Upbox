"""Order gate (G4, #261): the fabrication package for JLCPCB, built only from a tagged commit.

    python hw/tools/fab/fab.py build TAG            # release/TAG/: what goes to the factory
    python hw/tools/fab/fab.py build --head         # release/head-<sha>/: a trial from HEAD, not for ordering
    python hw/tools/fab/fab.py verify release/TAG   # the files still match SHA256SUMS (before and after upload)

`build TAG` checks out the tag into a scratch worktree, so uncommitted edits in your checkout never reach the factory.
It refuses when the tag is not on origin/main, the ledger at the tag is stale, the hand-board history is
inconsistent, a zone refill would change the board (stale fills reach the gerbers), the BOM split and the board
disagree, or a JLC viewer fix is still pending in hw/jlc_cpl_fixes.toml. A --head build only warns about the last
three and does not check the ledger.

release/TAG/ holds:
    <name>-gerbers.zip      gerbers (the board's plot settings) and Excellon drill files
    <name>-bom-jlc.csv      JLC BOM of the parts JLC places (route `jlc` in the BOM split)
    <name>-cpl-jlc.csv      JLC placement, corrected by hw/jlc_cpl_fixes.toml
    <name>-schematic.pdf
    hand-sourced.csv        parts soldered by hand (route `hand`): where they come from and why
    not-fitted.csv          parts left empty (route `dnp`)
    ledger.json, LEDGER.md  the design ledger at the tag (#260)
    MANIFEST.md             tag, commit, KiCad version, counts, every correction applied
    SHA256SUMS              `sha256sum -c SHA256SUMS` format

Board of record and split: hw/base_unit_hand/base_unit_unlocked.kicad_pcb, docs/prototype/bom-split.csv (in the tag).
kicad-cli from $KICAD_CLI, the PATH or the KiCad 10 install. The code that runs is this file; the data is the tag's.
"""
import argparse
import csv
import datetime
import hashlib
import pathlib
import shutil
import subprocess
import sys
import tempfile
import zipfile

HERE = pathlib.Path(__file__).resolve().parent
REPO = HERE.parents[2]
sys.path.insert(0, str(HERE))
sys.path.insert(0, str(REPO / "hw/tools/parts"))
import jlcfix  # noqa: E402
import proto_bom  # noqa: E402

BOARD = "hw/base_unit_hand/base_unit_unlocked.kicad_pcb"
SCH = "hw/base_unit_hand/base_unit_unlocked.kicad_sch"
SPLIT = "docs/prototype/bom-split.csv"
FIXES = "hw/jlc_cpl_fixes.toml"
NAME = "UpBox_BaseUnit"
# a 4-layer board must at least give these (kicad-cli names them <board>-<layer>.<ext>)
NEEDED_LAYERS = ("F_Cu", "In1_Cu", "In2_Cu", "B_Cu", "F_Mask", "B_Mask", "F_Silkscreen", "Edge_Cuts")
SUMS = "SHA256SUMS"


class GateError(Exception):
    pass


def git(*args, cwd=REPO):
    r = subprocess.run(["git", *args], cwd=cwd, capture_output=True, text=True)
    if r.returncode:
        raise GateError(f"git {' '.join(args)}: {r.stderr.strip()}")
    return r.stdout.strip()


def cli(*args):
    r = subprocess.run([proto_bom.kicad_cli(), *map(str, args)], capture_output=True, text=True)
    if r.returncode:
        raise GateError(f"kicad-cli {' '.join(map(str, args[:3]))}: {r.stderr.strip() or r.stdout.strip()}")
    return r.stdout


# ---------------------------------------------------------------- pure parts (tested)

def sha256(path):
    h = hashlib.sha256()
    with open(path, "rb") as f:
        for block in iter(lambda: f.read(1 << 16), b""):
            h.update(block)
    return h.hexdigest()


def write_sums(folder):
    names = sorted(p.name for p in folder.iterdir() if p.is_file() and p.name != SUMS)
    lines = [f"{sha256(folder / n)}  {n}" for n in names]
    (folder / SUMS).write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")
    return len(names)


def verify(folder):
    """Problems as strings: a file changed, missing, or not listed."""
    folder = pathlib.Path(folder)
    if not (folder / SUMS).exists():
        return [f"{folder}: no {SUMS}"]
    out, listed = [], set()
    for line in (folder / SUMS).read_text(encoding="utf-8").splitlines():
        digest, name = line.split(None, 1)
        name = name.lstrip("*")
        listed.add(name)
        p = folder / name
        if not p.exists():
            out.append(f"{name}: missing")
        elif sha256(p) != digest:
            out.append(f"{name}: changed since the build")
    for p in folder.iterdir():
        if p.is_file() and p.name != SUMS and p.name not in listed:
            out.append(f"{p.name}: not in {SUMS}")
    return out


def hand_reason(row):
    """Why a part is not placed by JLC, for hand-sourced.csv."""
    if row.get("note", "").strip():
        return row["note"].strip()
    cls = row.get("jlc_class") or "unknown class"
    return f"{cls} part, not in the JLC assembly; soldered by hand at stage {row.get('stage') or '?'}"


def hand_rows(split):
    rows = []
    for r in split:
        if r["route"] == "hand":
            rows.append({"ref": r["ref"], "value": r.get("value", ""), "footprint": r.get("footprint", ""),
                         "lcsc": r.get("lcsc", ""), "buy_at": r.get("source", ""), "mfr": r.get("mfr", ""),
                         "mpn": r.get("mpn", ""), "mouser_pn": r.get("mouser_pn", ""), "stage": r.get("stage", ""),
                         "reason": hand_reason(r)})
    return sorted(rows, key=lambda r: proto_bom.ref_key(r["ref"]))


def corrections(cpl, pos, bom, fixes):
    """One row per placed part a correction touched: (ref, lcsc, footprint, kicad rot, jlc rot, shift mm, notes)."""
    placed = {r["Ref"]: r for r in pos}
    sch = {r["Reference"]: r for r in bom}
    out = []
    for row in cpl:
        ref = row["Designator"]
        fp, lcsc = sch[ref]["Footprint"].split(":")[-1], sch[ref]["LCSC"]
        notes = fixes.rules_for(fp, lcsc)
        if not notes:
            continue
        p = placed[ref]
        x, y = float(p["PosX"]), float(p["PosY"])
        cx, cy = float(row["Mid X"].removesuffix("mm")), float(row["Mid Y"].removesuffix("mm"))
        shift = ((cx - x) ** 2 + (cy - y) ** 2) ** 0.5
        out.append((ref, lcsc, fp, f"{float(p['Rot']):g}", row["Rotation"], f"{shift:.3f}", notes))
    return out


def pending(cpl, bom, fixes):
    sch = {r["Reference"]: r for r in bom}
    out = []
    for row in cpl:
        for e in fixes.pending_for(row["Designator"], sch[row["Designator"]]["LCSC"]):
            out.append((row["Designator"], e["note"]))
    return out


# ---------------------------------------------------------------- build

def resolve(tag, head):
    if head:
        sha = git("rev-parse", "HEAD")
        return sha, f"head-{sha[:7]}"
    try:
        git("rev-parse", "--verify", "--quiet", f"refs/tags/{tag}")
    except GateError:
        raise GateError(f"{tag} is not a tag: tag the commit on main first (git tag -a {tag} -m ...; git push origin {tag})")
    sha = git("rev-parse", f"{tag}^{{commit}}")
    git("fetch", "--quiet", "origin", "main")
    r = subprocess.run(["git", "merge-base", "--is-ancestor", sha, "origin/main"], cwd=REPO)
    if r.returncode:
        raise GateError(f"{tag} ({sha[:7]}) is not on origin/main: release only what main has")
    return sha, tag


def stale_fills(board, tmp):
    """Gerbers carry the zone fills saved in the board: a refill must not change it. Message, or "" when current."""
    copy = tmp / "refill" / board.name
    copy.parent.mkdir()
    for f in board.parent.iterdir():
        if f.is_file() and f.suffix in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
            shutil.copy2(f, copy.parent / f.name)
    cli("pcb", "drc", "--refill-zones", "--save-board", "-o", tmp / "refill.rpt", copy)
    if copy.read_bytes() == board.read_bytes():
        return ""
    return (f"{BOARD}: a zone refill changes the board, so its saved fills are stale. Refill (B) in KiCad, "
            "save, commit with a handpatch.py manual entry, tag again")


def gerbers(board, tmp, dest):
    g = tmp / "gerber"
    g.mkdir()
    cli("pcb", "export", "gerbers", "--board-plot-params", "-o", f"{g}/", board)
    cli("pcb", "export", "drill", "--format", "excellon", "--excellon-separate-th", "--drill-origin", "absolute",
        "--excellon-units", "mm", "--generate-map", "--map-format", "gerberx2", "-o", f"{g}/", board)
    files = sorted(p for p in g.iterdir() if p.is_file())
    missing = [layer for layer in NEEDED_LAYERS if not any(f"-{layer}." in p.name for p in files)]
    if missing:
        raise GateError(f"gerbers without {', '.join(missing)}: check the board's plot settings")
    if not any(p.suffix == ".drl" for p in files):
        raise GateError("no drill file")
    with zipfile.ZipFile(dest, "w", zipfile.ZIP_DEFLATED) as z:
        for p in files:
            info = zipfile.ZipInfo(p.name, date_time=(2000, 1, 1, 0, 0, 0))   # entry dates out of the hash
            info.compress_type = zipfile.ZIP_DEFLATED
            z.writestr(info, p.read_bytes())
    return len(files)


def write_csv(path, rows, fields):
    with open(path, "w", encoding="utf-8", newline="") as f:
        w = csv.DictWriter(f, fieldnames=fields, extrasaction="ignore")
        w.writeheader()
        w.writerows(rows)


def manifest(path, *, label, sha, head, version, counts, fixes_rows, waiting, hand, dnp, ledger_line):
    when = git("show", "-s", "--format=%cI", sha)
    lines = [f"# Fabrication package {label}", ""]
    if head:
        lines += ["**Trial build from HEAD, not a release: do not order from it.**", ""]
    lines += [
        "| | |", "|---|---|",
        f"| Commit | `{sha}` ({when}) |",
        f"| Built | {datetime.datetime.now(datetime.timezone.utc).isoformat(timespec='seconds')} with KiCad {version} |",
        f"| Board | `{BOARD}` |",
        f"| Gerber and drill files | {counts['gerbers']} |",
        f"| JLC places | {counts['cpl']} parts, {counts['bom']} BOM lines |",
        f"| Hand soldered / not fitted | {len(hand)} / {len(dnp)} (`hand-sourced.csv`, `not-fitted.csv`) |",
        f"| Ledger | {ledger_line} |",
        "",
        "## Placement corrections applied (`hw/jlc_cpl_fixes.toml`)",
        "",
        "| Ref | LCSC | Footprint | KiCad rot | JLC rot | Centre shift mm | Why |",
        "|---|---|---|---|---|---|---|",
    ]
    lines += [f"| {r} | {c} | {fp} | {a} | {b} | {s} | {'; '.join(n)} |" for r, c, fp, a, b, s, n in fixes_rows]
    if waiting:
        lines += ["", "## Pending viewer fixes (block a release)", ""]
        lines += [f"- **{ref}**: {note}" for ref, note in waiting]
    lines += [
        "", "## Upload (G4)", "",
        "1. `python hw/tools/fab/fab.py verify <this folder>` passes.",
        "2. Upload exactly these files to JLC: the gerber zip, then the BOM and CPL in the assembly step.",
        "3. Check the 2D placement preview (jlc-order skill §3). A part that is wrong is fixed in "
        "`hw/jlc_cpl_fixes.toml`, committed, tagged again and rebuilt: **no fixes in JLC's viewer**.",
        "4. Buy the parts in `hand-sourced.csv`.",
    ]
    path.write_text("\n".join(lines) + "\n", encoding="utf-8", newline="\n")


def build(tag=None, head=False, out=None, name=NAME):
    sha, label = resolve(tag, head)
    dest = pathlib.Path(out or REPO / "release") / label
    if dest.exists():
        if not head:
            raise GateError(f"{dest} exists: a release is never rebuilt over (delete it if it was never uploaded)")
        shutil.rmtree(dest)
    with tempfile.TemporaryDirectory() as t:
        tmp = pathlib.Path(t)
        tree = tmp / "tree"
        git("worktree", "add", "--detach", "--quiet", str(tree), sha)
        try:
            return _build(tree, tmp, dest, sha, label, head, name)
        finally:
            subprocess.run(["git", "worktree", "remove", "--force", str(tree)], cwd=REPO, capture_output=True)


def _build(tree, tmp, dest, sha, label, head, name):
    py = sys.executable
    if head:
        ledger_line = "not checked in a trial build (CI checks it on every PR)"
    else:
        r = subprocess.run([py, "hw/tools/ledger/ledger.py", "--check"], cwd=tree, capture_output=True, text=True)
        if r.returncode:
            raise GateError("the ledger at the tag is stale:\n" + r.stdout[-2000:])
        ledger_line = "current at the tag (`ledger.py --check`)"
        r = subprocess.run([py, "hw/tools/tidy/handpatch.py", "check"], cwd=tree, capture_output=True, text=True)
        if r.returncode:
            raise GateError("hand-board history:\n" + r.stdout)
    stale = stale_fills(tree / BOARD, tmp)
    if stale and not head:
        raise GateError(stale)
    if not (tree / FIXES).exists():
        raise GateError(f"{FIXES} is not in this commit: tag a commit made after #261")
    fixes = jlcfix.load(tree / FIXES)
    if fixes.problems():
        raise GateError(f"{FIXES}:\n  " + "\n  ".join(fixes.problems()))
    split = proto_bom.read_csv(tree / SPLIT)
    pos, bom = proto_bom.export(tmp, tree / BOARD, tree / SCH)
    bom_rows, cpl, errors = proto_bom.filter_split(split, pos, bom, fixes)
    if errors:
        raise GateError("BOM split and board disagree:\n  " + "\n  ".join(errors))
    waiting = pending(cpl, bom, fixes)
    if waiting and not head:
        raise GateError("JLC viewer fixes not in the repo yet (hw/jlc_cpl_fixes.toml [[pending]]):\n  "
                        + "\n  ".join(f"{r}: {n}" for r, n in waiting))

    dest.mkdir(parents=True)
    counts = {"gerbers": gerbers(tree / BOARD, tmp, dest / f"{name}-gerbers.zip"), "cpl": len(cpl), "bom": len(bom_rows)}
    proto_bom.write(dest / f"{name}-bom-jlc.csv", bom_rows, ["Comment", "Designator", "Footprint", "LCSC"])
    proto_bom.write(dest / f"{name}-cpl-jlc.csv", cpl, ["Designator", "Mid X", "Mid Y", "Layer", "Rotation"])
    cli("sch", "export", "pdf", "-o", dest / f"{name}-schematic.pdf", tree / SCH)
    hand = hand_rows(split)
    write_csv(dest / "hand-sourced.csv", hand, ["ref", "value", "footprint", "lcsc", "buy_at", "mfr", "mpn",
                                                 "mouser_pn", "stage", "reason"])
    dnp = sorted((r for r in split if r["route"] == "dnp"), key=lambda r: proto_bom.ref_key(r["ref"]))
    write_csv(dest / "not-fitted.csv", dnp, ["ref", "value", "footprint", "note"])
    for f in ("hw/ledger.json", "hw/LEDGER.md"):
        shutil.copy2(tree / f, dest / pathlib.Path(f).name)
    version = cli("version").strip()
    manifest(dest / "MANIFEST.md", label=label, sha=sha, head=head, version=version, counts=counts,
             fixes_rows=corrections(cpl, pos, bom, fixes), waiting=waiting, hand=hand, dnp=dnp,
             ledger_line=ledger_line)
    n = write_sums(dest)
    print(f"{dest}: {n} files, {counts['gerbers']} gerber/drill, JLC {counts['cpl']} parts / {counts['bom']} lines, "
          f"hand {len(hand)}, not fitted {len(dnp)}")
    if stale:
        print(f"WARNING {stale}")
    for ref, note in waiting:
        print(f"PENDING {ref}: {note.splitlines()[0][:100]}...")
    return dest


def main(argv=None):
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = ap.add_subparsers(dest="cmd", required=True)
    b = sub.add_parser("build")
    b.add_argument("tag", nargs="?")
    b.add_argument("--head", action="store_true")
    b.add_argument("--out", type=pathlib.Path)
    b.add_argument("--name", default=NAME)
    v = sub.add_parser("verify")
    v.add_argument("folder", type=pathlib.Path)
    a = ap.parse_args(argv)
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(encoding="utf-8")
    if a.cmd == "verify":
        out = verify(a.folder)
        for p in out:
            print(p)
        print(f"{a.folder}: {'FAIL' if out else 'every file matches ' + SUMS}")
        return 1 if out else 0
    if bool(a.tag) == a.head:
        ap.error("give a TAG or --head")
    try:
        build(a.tag, a.head, a.out, a.name)
    except GateError as e:
        print(f"order gate: {e}", file=sys.stderr)
        return 1
    return 0


if __name__ == "__main__":
    sys.exit(main())

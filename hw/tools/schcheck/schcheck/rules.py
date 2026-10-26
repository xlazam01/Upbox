"""The CI-checkable rules of docs/requirements/REQ-SCH-schematic-rules.md that ERC does not cover.
Each check takes the loaded project and yields Violations."""
import pathlib
import re
from dataclasses import dataclass

from .connectivity import Graph
from .geometry import Box, length, same, seg_intersection

# ---------------------------------------------------------------- project policy
SYSTEM_NETS = {"GND", "+3V3", "+5V", "+12V_IN"}          # SCH-HIE-07 allow-list
REF_PREFIXES = {"R", "C", "L", "D", "Q", "U", "J", "F", "Y", "TP", "SW"}   # SCH-NAM-02
NOTE_HEADINGS = ("Purpose:", "Requirements:", "Status:", "Interface:", "Key refs:")  # SCH-NOT-01
STATUSES = {"DRAFT", "REVIEW", "RELEASED"}               # SCH-NOT-03
MAX_DEPTH = 2                                            # SCH-HIE-08, levels below the root
MAX_WIRE_MM = 100.0                                      # SCH-RDB-09
FRAME_MM = 10.0                                          # SCH-HIE-09, drawing-sheet border inset
PART_FIELDS = ("MPN", "LCSC")                            # SCH-PRT-02
PLACEHOLDERS = {"", "TBD", "TODO", "?", "-", "~", "N/A"}
ERC_ERRORS = ("four_way_junction", "endpoint_off_grid", "similar_labels", "similar_label_and_power",
              "similar_power")                           # SCH-STD-01
RAIL = re.compile(r"^[+-]\d+V\d*(_[A-Z0-9]+)*$")         # SCH-NAM-05
NET_TOKEN = re.compile(r"^[A-Z0-9+\-][A-Z0-9_+\-]*$")    # SCH-NAM-03 style
REQ_ID = re.compile(r"\b[A-Z][A-Z0-9]*(?:-[A-Z0-9]+)+\b")
EXCEPTION_LINE = "Package exceptions:"                   # SCH-PRT-03 escape hatch, refs listed in the note
SHARED_LINE = "Shared decoupling:"                       # SCH-RDB-04 escape hatch
PIN_NAMED_LINE = "Pin-named labels:"                  # SCH-NAM-06: a digit from the part's pin name
BULK_LINE = "Bulk capacitors:"                           # SCH-RDB-04: rail caps that decouple no IC on the sheet


@dataclass(frozen=True)
class Violation:
    rule: str
    file: str
    where: str
    message: str

    def __str__(self):
        return f"{self.rule}  {self.file}  {self.where}  {self.message}"


def _at(p):
    return f"({p[0]:.2f}, {p[1]:.2f})"


def _refs(sf):
    return [s for s in sf.symbols if not s.power and not s.ref.startswith("#")]


def _prefix(ref):
    m = re.match(r"[A-Z]+", ref)
    return m.group(0) if m else ref


def _note(sf):
    """The design note: the first text box or text that carries all the headings."""
    for n in sf.notes:
        if all(re.search(rf"^\s*{re.escape(h)}", n, re.M) for h in NOTE_HEADINGS):
            return n
    return None


def _note_line(note, heading):
    """The text after a heading, with indented continuation lines joined (long Interface lists wrap)."""
    m = re.search(rf"^\s*{re.escape(heading)}\s*(.*(?:\n[ \t]+\S.*)*)", note or "", re.M)
    return " ".join(s.strip() for s in m.group(1).split("\n")) if m else None


def _instance_counts(project):
    counts = {}
    for i in project.instances[1:]:
        counts[i.file.path.name] = counts.get(i.file.path.name, 0) + 1
    return counts


def _children(project):
    """Every non-root sheet file once."""
    seen, out = set(), []
    for i in project.instances[1:]:
        if i.file.path.name not in seen:
            seen.add(i.file.path.name)
            out.append(i.file)
    return out


def _all_files(project):
    return [project.root] + _children(project)


# ---------------------------------------------------------------- 1. geometry
def check_text_overlap(project):
    """SCH-RDB-05: no text over wires, symbols or other text; label text horizontal."""
    for sf in _all_files(project):
        name = sf.path.name
        texts = sf.texts
        for i, t in enumerate(texts):
            if t.kind in ("label", "global_label", "hierarchical_label", "sheet_pin") and int(t.angle) % 180 == 90:
                yield Violation("SCH-RDB-05", name, _at((t.box.x1, t.box.y1)), f"label '{t.text}' is vertical")
            for u in texts[i + 1:]:
                if t.box.overlaps(u.box):
                    yield Violation("SCH-RDB-05", name, _at((t.box.x1, t.box.y1)),
                                    f"{t.kind} '{_short(t.text)}' overlaps {u.kind} '{_short(u.text)}'")
            for a, b in sf.wires:
                if t.box.hits_segment(a, b):
                    yield Violation("SCH-RDB-05", name, _at((t.box.x1, t.box.y1)),
                                    f"{t.kind} '{_short(t.text)}' overlaps wire {_at(a)}-{_at(b)}")
            for s in sf.symbols:
                if s is t.owner and s.power:
                    continue
                if t.box.overlaps(s.body):
                    yield Violation("SCH-RDB-05", name, _at((t.box.x1, t.box.y1)),
                                    f"{t.kind} '{_short(t.text)}' overlaps symbol {s.ref}")
                for p in s.pins:
                    if t.box.hits_segment(p.pos, p.end):
                        yield Violation("SCH-RDB-05", name, _at((t.box.x1, t.box.y1)),
                                        f"{t.kind} '{_short(t.text)}' overlaps pin {s.ref}.{p.number}")
                        break
            if t.kind not in ("sheet_pin", "sheet_field"):
                for sh in sf.sheets:
                    if t.box.overlaps(sh.box):
                        yield Violation("SCH-RDB-05", name, _at((t.box.x1, t.box.y1)),
                                        f"{t.kind} '{_short(t.text)}' overlaps sheet {sh.name}")


def _short(s, n=24):
    s = str(s).split("\n")[0]
    return s if len(s) <= n else s[:n - 1] + "…"


def check_wires_through_symbols(project):
    """SCH-RDB-06: no wire through a symbol body or over an unrelated pin."""
    for sf in _all_files(project):
        for a, b in sf.wires:
            for s in sf.symbols:
                if s.body.hits_segment(a, b, d=0.1):
                    yield Violation("SCH-RDB-06", sf.path.name, _at(a), f"wire {_at(a)}-{_at(b)} crosses symbol {s.ref}")
                for p in s.pins:
                    hit = seg_intersection(a, b, p.pos, p.end)
                    if hit is None:
                        continue
                    if hit != "overlap" and same(hit, p.pos) and (same(a, p.pos) or same(b, p.pos)):
                        continue   # the wire ends on this pin: a real connection
                    yield Violation("SCH-RDB-06", sf.path.name, _at(a),
                                    f"wire {_at(a)}-{_at(b)} runs over pin {s.ref}.{p.number}")
            for sh in sf.sheets:
                if sh.box.hits_segment(a, b, d=0.1):
                    yield Violation("SCH-RDB-06", sf.path.name, _at(a), f"wire {_at(a)}-{_at(b)} crosses sheet {sh.name}")


def check_wire_length(project):
    """SCH-RDB-09: long runs become labelled nets."""
    for sf in _all_files(project):
        for a, b in sf.wires:
            if length(a, b) > MAX_WIRE_MM:
                yield Violation("SCH-RDB-09", sf.path.name, _at(a),
                                f"wire {length(a, b):.0f} mm long (limit {MAX_WIRE_MM:.0f} mm): use labels")


def check_junction_dots(project):
    """SCH-RDB-07: every T-connection carries a junction dot (four-way joins are an ERC error);
    wires never lie on top of each other."""
    for sf in _all_files(project):
        dirs = {}   # point -> set of directions leaving it
        for a, b in sf.wires:
            for p, q in ((a, b), (b, a)):
                k = (round(p[0], 3), round(p[1], 3))
                d = length(p, q) or 1.0
                dirs.setdefault(k, set()).add((round((q[0] - p[0]) / d, 2), round((q[1] - p[1]) / d, 2)))
        for k in dirs:
            for a, b in sf.wires:
                if _interior(k, a, b):
                    d = length(a, b)
                    u = (round((b[0] - a[0]) / d, 2), round((b[1] - a[1]) / d, 2))
                    dirs[k] |= {u, (-u[0], -u[1])}
        pins = {(round(p.pos[0], 3), round(p.pos[1], 3)) for s in sf.symbols for p in s.pins}
        dots = {(round(j[0], 3), round(j[1], 3)) for j in sf.junctions}
        for k, ds in dirs.items():
            if len(ds) + (1 if k in pins else 0) >= 3 and k not in dots:
                yield Violation("SCH-RDB-07", sf.path.name, _at(k), "T-connection without a junction dot")
        for i, (a, b) in enumerate(sf.wires):
            for c, d in sf.wires[i + 1:]:
                if seg_intersection(a, b, c, d) == "overlap":
                    yield Violation("SCH-RDB-07", sf.path.name, _at(a), f"wires {_at(a)}-{_at(b)} and {_at(c)}-{_at(d)} overlap")


def _interior(p, a, b):
    from .geometry import on_segment
    return on_segment(p, a, b) and not same(p, a) and not same(p, b)


def check_border(project):
    """SCH-HIE-09: everything inside the drawing-sheet frame."""
    for sf in _all_files(project):
        w, h = sf.paper
        frame = Box(FRAME_MM, FRAME_MM, w - FRAME_MM, h - FRAME_MM)
        boxes = [(s.ref, s.body) for s in sf.symbols] + [(t.text, t.box) for t in sf.texts]
        boxes += [(f"wire {_at(a)}", Box.around([a, b])) for a, b in sf.wires]
        boxes += [(sh.name, sh.box) for sh in sf.sheets]
        for what, bx in boxes:
            if not bx.inside(frame):
                yield Violation("SCH-HIE-09", sf.path.name, _at((bx.x1, bx.y1)), f"'{_short(what)}' outside the sheet frame")


def check_annotation_visible(project):
    """SCH-RDB-10: reference and value shown; capacitors state their voltage; IC and connector pin numbers shown."""
    for sf in _all_files(project):
        for s in _refs(sf):
            for f in ("Reference", "Value"):
                if f not in s.shown:
                    yield Violation("SCH-RDB-10", sf.path.name, s.ref, f"{f} is hidden")
            if _prefix(s.ref) == "C" and not re.search(r"\d+(\.\d+)?\s*V\b", s.value):
                yield Violation("SCH-RDB-10", sf.path.name, s.ref, f"capacitor value '{s.value}' states no voltage rating")
            if _prefix(s.ref) in ("U", "J") and s.pin_numbers_hidden:
                yield Violation("SCH-RDB-10", sf.path.name, s.ref, "pin numbers are hidden")


# ---------------------------------------------------------------- 2. decoupling
def check_decoupling(project):
    """SCH-RDB-04: decoupling caps sit on their IC's sheet, wired straight to the supply pin, one per pin."""
    for sf in _all_files(project):
        g = Graph(sf)
        note = _note(sf) or ""
        shared = set(REQ_ID.findall(_note_line(note, SHARED_LINE) or "")) | set(
            re.findall(r"\b[A-Z]+\d+\b", _note_line(note, SHARED_LINE) or ""))
        bulk = set(re.findall(r"\b[A-Z]+\d+\b", _note_line(note, BULK_LINE) or ""))
        ic_supply = {}   # wire group -> set of supply pin positions

        def is_supply(grp):   # a named rail, or fed by a regulator output on this sheet
            return not g.is_gnd(grp) and (g.names(grp) or any(
                p.etype == "power_out" and not s.power for s, p in g.pins_in(grp)))
        for s in _refs(sf):
            if _prefix(s.ref) in ("R", "C", "L", "D", "J", "TP", "F", "SW", "Y"):
                continue
            for p in s.pins:
                if p.etype == "power_in":
                    grp = g.group(p.pos)
                    if is_supply(grp):
                        ic_supply.setdefault(grp, {})[(round(p.pos[0], 2), round(p.pos[1], 2))] = s.ref
        caps_on = {}
        for s in _refs(sf):
            if _prefix(s.ref) != "C" or len(s.pins) != 2:
                continue
            g1, g2 = (g.group(p.pos) for p in s.pins)
            if g.is_gnd(g1) == g.is_gnd(g2):
                continue
            rail = g2 if g.is_gnd(g1) else g1
            names = g.names(rail)
            if rail in ic_supply:
                caps_on[rail] = caps_on.get(rail, 0) + 1
                continue
            on_sheet = [grp for grp in ic_supply if g.names(grp) & names]
            if on_sheet:
                yield Violation("SCH-RDB-04", sf.path.name, _at(s.at),
                                f"{s.ref} reaches its IC supply pin only through a label; draw a direct wire")
            elif any(RAIL.match(n) for n in names) and s.ref not in bulk:
                yield Violation("SCH-RDB-04", sf.path.name, _at(s.at),
                                f"{s.ref} decouples {sorted(names)} but no IC supply pin is on this sheet; "
                                f"list a rail's bulk capacitor under '{BULK_LINE}'")
        for grp, pins in ic_supply.items():
            n = caps_on.get(grp, 0)
            refs = set(pins.values())
            if n < len(pins) and not (refs & shared):
                yield Violation("SCH-RDB-04", sf.path.name, _at(next(iter(pins))),
                                f"{len(pins)} supply pin(s) of {', '.join(sorted(refs))} share {n} decoupling cap(s); "
                                f"add one per pin or list the IC under '{SHARED_LINE}'")


# ---------------------------------------------------------------- 3. design notes
def check_notes(project):
    """SCH-NOT-01..05: the on-sheet design note and its content."""
    req_text = _requirements_text(project)
    for sf in _all_files(project):
        name = sf.path.name
        note = _note(sf)
        if note is None:
            yield Violation("SCH-NOT-01", name, "-", f"no design note with {', '.join(NOTE_HEADINGS)}")
            continue
        reqs = REQ_ID.findall(_note_line(note, "Requirements:") or "")
        if not reqs:
            yield Violation("SCH-NOT-02", name, "-", "design note lists no requirement IDs")
        for r in reqs:
            if req_text is not None and r not in req_text:
                yield Violation("SCH-NOT-02", name, "-", f"requirement {r} not found in docs/requirements/")
        status = (_note_line(note, "Status:") or "").split()
        if not status or status[0] not in STATUSES:
            yield Violation("SCH-NOT-03", name, "-", f"status must be one of {', '.join(sorted(STATUSES))}")
        if sf is not project.root:
            iface = _interface_names(_note_line(note, "Interface:") or "")
            hier = {lb.name for lb in sf.labels if lb.kind == "hierarchical_label"}
            power = {s.value for s in sf.symbols if s.power}
            missing, extra = hier - iface, iface - hier - power
            if missing:
                yield Violation("SCH-NOT-04", name, "-", f"note Interface lacks {sorted(missing)}")
            if extra:
                yield Violation("SCH-NOT-04", name, "-", f"note Interface names {sorted(extra)}, not on the sheet")
        for line in note.split("\n"):
            if line.strip().startswith("Key refs:"):
                continue
            if re.search(r"\b\d{4}-\d{2}-\d{2}\b", line) or re.match(r"\s*(Rev(ision)?|Date)\s*[:=]", line):
                if "${" not in line:
                    yield Violation("SCH-NOT-05", name, "-",
                                    f"typed revision/date '{line.strip()}': use ${{REVISION}} / ${{ISSUE_DATE}}")


def _interface_names(line):
    line = re.sub(r"\([^)]*\)", " ", line)
    return {t for t in re.split(r"[,;\s]+", line) if t}


def _requirements_text(project):
    if project.req_dir is not None:
        return "\n".join(p.read_text(encoding="utf-8") for p in sorted(pathlib.Path(project.req_dir).glob("*.md")))
    d = project.dir.resolve()
    for _ in range(8):
        req = d / "docs" / "requirements"
        if req.is_dir():
            return "\n".join(p.read_text(encoding="utf-8") for p in sorted(req.glob("*.md")))
        if d.parent == d:
            break
        d = d.parent
    return None


def check_instance_fields(project):
    """SCH-NOT-06: each instance of a repeated sheet carries its own data in sheet fields."""
    counts = _instance_counts(project)
    for sf in _all_files(project):
        by_file = {}
        for sh in sf.sheets:
            by_file.setdefault(sh.file, []).append(sh)
        for file, shs in by_file.items():
            if counts.get(file, 0) < 2:
                continue
            for sh in shs:
                if not sh.fields:
                    yield Violation("SCH-NOT-06", sf.path.name, sh.name, "repeated sheet without per-instance sheet fields")
            for key in {k for sh in shs for k in sh.fields}:
                vals = [sh.fields.get(key) for sh in shs]
                if len(set(vals)) < len(vals):
                    yield Violation("SCH-NOT-06", sf.path.name, file, f"sheet field '{key}' repeats across instances: {vals}")


# ---------------------------------------------------------------- 4. naming
def check_naming(project):
    """SCH-NAM-02..06, NAM-08."""
    counts = _instance_counts(project)
    all_names = []
    for sf in _all_files(project):
        name = sf.path.name
        g = Graph(sf)
        for s in _refs(sf):
            if _prefix(s.ref) not in REF_PREFIXES:
                yield Violation("SCH-NAM-02", name, s.ref, f"reference prefix '{_prefix(s.ref)}' not in {sorted(REF_PREFIXES)}")
        nets = {lb.name for lb in sf.labels} | {s.value for s in sf.symbols if s.power and s.value != "PWR_FLAG"}
        for n in sorted(nets):
            if "~{" in n or re.search(r"(#|_n|_B|_L|_b)$", n) or re.match(r"^(n|N_)[A-Z]", n):
                yield Violation("SCH-NAM-04", name, n, "active-low signals end in _N")
            elif not NET_TOKEN.match(n):
                yield Violation("SCH-NAM-03", name, n, "net names are uppercase tokens with underscores")
            elif (n[0] in "+-" or re.match(r"^\d+V", n)) and not RAIL.match(n):
                yield Violation("SCH-NAM-05", name, n, "rails are named +<V>V<suffix>, e.g. +12V_SW, +3V3")
        for sh in sf.sheets:
            for sp in sh.pins:
                if any(same(sp.pos, nc) for nc in sf.no_connects):
                    continue   # capped with a no-connect: the net does not leave the sheet here
                grp = g.group(sp.pos)
                if not g.names(grp):
                    yield Violation("SCH-NAM-03", name, f"{sh.name}.{sp.name}", "net leaving the sheet has no name (add a label)")
        for sh in sf.sheets:
            all_names.append(sh.name)
            if counts.get(sh.file, 0) > 1 and not re.match(r"^.+_\d+$", sh.name):
                yield Violation("SCH-NAM-08", name, sh.name, "instances of a repeated sheet end in their number, e.g. Power_Output_1")
    for sf in _children(project):
        if counts.get(sf.path.name, 0) > 1:
            pin_named = set(re.split(r"[,;\s]+", _note_line(_note(sf) or "", PIN_NAMED_LINE) or ""))
            for lb in sf.labels:
                if lb.kind == "hierarchical_label" and re.search(r"\d$", lb.name) and lb.name not in pin_named:
                    yield Violation("SCH-NAM-06", sf.path.name, lb.name, "labels in a repeated sheet are generic (no channel number)")
    for n in sorted({n for n in all_names if all_names.count(n) > 1}):
        yield Violation("SCH-NAM-08", project.root.path.name, n, "sheet instance name is not unique")


# ---------------------------------------------------------------- 5. parts
def check_part_fields(project):
    """SCH-PRT-02: every BOM symbol has manufacturer and LCSC part numbers."""
    for sf in _all_files(project):
        for s in _refs(sf):
            if not s.in_bom:
                continue
            for f in PART_FIELDS:
                if s.fields.get(f, "").strip().upper() in PLACEHOLDERS:
                    yield Violation("SCH-PRT-02", sf.path.name, s.ref, f"{f} missing or placeholder ('{s.fields.get(f, '')}')")


def check_packages(project):
    """SCH-PRT-03: 0402 passives; 0805 caps where the voltage needs it; anything else listed in the note."""
    for sf in _all_files(project):
        g = Graph(sf)
        note = _note(sf) or ""
        excepted = set(re.findall(r"\b[A-Z]+\d+\b", _note_line(note, EXCEPTION_LINE) or ""))
        for s in _refs(sf):
            pre = _prefix(s.ref)
            if pre not in ("R", "C", "L"):
                continue
            fp = s.footprint
            if "_0402_" in fp or s.ref in excepted:
                continue
            if pre == "C" and "_0805_" in fp:
                names = set().union(*(g.names(g.group(p.pos)) for p in s.pins))
                rated = [float(v) for v in re.findall(r"(\d+(?:\.\d+)?)\s*V\b", s.value)]
                if any(n.startswith("+12V") for n in names) or any(v >= 25 for v in rated):
                    continue
            yield Violation("SCH-PRT-03", sf.path.name, s.ref,
                            f"package '{fp or 'none'}' not allowed; use 0402 or list {s.ref} under '{EXCEPTION_LINE}'")


def report_library_origin(project):
    """SCH-PRT-01 (report only): symbols from project libraries need a reason in the note."""
    out = []
    for sf in _all_files(project):
        for s in sf.symbols:
            lib = s.lib_id.split(":")[0]
            if lib in project.project_libs:
                out.append(f"SCH-PRT-01  {sf.path.name}  {s.ref}  {s.lib_id} comes from project library '{lib}'")
    return out


# ---------------------------------------------------------------- 6. hierarchy
def check_hierarchy(project):
    """SCH-HIE-02, 03, 04, 06, 07, 08."""
    root = project.root
    for s in _refs(root):
        if _prefix(s.ref) not in ("J", "SW"):                      # panel parts: connectors and panel switches
            yield Violation("SCH-HIE-03", root.path.name, s.ref, "root holds only panel parts and sheet symbols")
    for sf in _children(project):
        for s in _refs(sf):
            if _prefix(s.ref) == "J":
                yield Violation("SCH-HIE-04", sf.path.name, s.ref, "connectors belong on the root sheet")
    for sf in _all_files(project):
        for sh in sf.sheets:
            for sp in sh.pins:
                left = abs(sp.pos[0] - sh.box.x1) < 0.01
                right = abs(sp.pos[0] - sh.box.x2) < 0.01
                if sp.etype == "input" and not left:
                    yield Violation("SCH-HIE-06", sf.path.name, f"{sh.name}.{sp.name}", "input sheet pins go on the left edge")
                if sp.etype == "output" and not right:
                    yield Violation("SCH-HIE-06", sf.path.name, f"{sh.name}.{sp.name}", "output sheet pins go on the right edge")
        for lb in sf.labels:
            if lb.kind == "global_label" and lb.name not in SYSTEM_NETS:
                yield Violation("SCH-HIE-07", sf.path.name, lb.name, f"global label not in system nets {sorted(SYSTEM_NETS)}")
        for s in sf.symbols:
            if s.power and s.value != "PWR_FLAG" and s.value not in SYSTEM_NETS:
                yield Violation("SCH-HIE-07", sf.path.name, s.value,
                                f"power symbol '{s.value}' is global; per-channel rails use hierarchical pins")
    for i in project.instances:
        if i.depth > MAX_DEPTH:
            yield Violation("SCH-HIE-08", i.file.path.name, i.path, f"hierarchy depth {i.depth} > root + {MAX_DEPTH}")
    seen = {}
    for sf in _children(project):
        key = _normalised(sf.raw)
        if key in seen:
            yield Violation("SCH-HIE-02", sf.path.name, "-", f"same content as {seen[key]}: instantiate one sheet file instead")
        seen.setdefault(key, sf.path.name)


def _normalised(raw):
    t = re.sub(r'\(uuid "[^"]*"\)', "", raw)
    t = re.sub(r"\(instances.*?\n\t\t\)\n", "", t, flags=re.S)
    t = re.sub(r"\(title_block.*?\n\t\)", "", t, flags=re.S)
    return re.sub(r"\s+", " ", t)


# ---------------------------------------------------------------- 7. ERC configuration
def check_erc_config(project):
    """SCH-STD-01: the committed ERC severities raise the style checks to errors."""
    sev = project.settings.get("erc", {}).get("rule_severities", {})
    for key in ERC_ERRORS:
        if sev.get(key) != "error":
            yield Violation("SCH-STD-01", f"{project.name}.kicad_pro", key,
                            f"ERC severity is '{sev.get(key, 'default')}', must be 'error'")


CHECKS = [check_text_overlap, check_wires_through_symbols, check_wire_length, check_junction_dots, check_border,
          check_annotation_visible,
          check_decoupling, check_notes, check_instance_fields, check_naming, check_part_fields, check_packages,
          check_hierarchy, check_erc_config]


def run(project):
    out = []
    for c in CHECKS:
        out.extend(c(project))
    return sorted(set(out), key=lambda v: (v.rule, v.file, v.where, v.message))

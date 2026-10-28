"""Side columns of a block sheet: the Function text on the left of the circuit, the requirement table on the right.

`layout(page, function)` moves the circuit right, reflows the design note above it, places both columns and picks the
smallest A-size paper that holds them. Text is wrapped here with the KiCad stroke font's character widths, so every
line break and box height on the sheet is the one computed here, not KiCad's own wrap. The table rows come from the
requirement IDs in the note's Requirements line and the Summary column of docs/requirements/REQ-*.md."""
import math
import pathlib
import re

G = 1.27  # mm per grid unit

# Advance width of each character as a fraction of the font size, KiCad 10 stroke font (measured with pcbnew)
_W = {"!": .4762, '"': .7619, "#": 1.0, "$": .9524, "%": 1.1429, "&": 1.2381, "'": .4762, "(": .6667, ")": .6667,
      "*": .7619, "+": 1.2381, ",": .4762, "-": 1.2381, ".": .4762, "/": 1.0476, ":": .4762, ";": .4762, "<": 1.2381,
      "=": 1.2381, ">": 1.2381, "?": .8571, "@": 1.2857, "A": .8571, "B": 1.0, "C": 1.0, "D": 1.0, "E": .9048,
      "F": .8571, "G": 1.0, "H": 1.0476, "I": .4762, "J": .7619, "K": 1.0, "L": .8095, "M": 1.1429, "N": 1.0476,
      "O": 1.0476, "P": 1.0, "Q": 1.0476, "R": 1.0, "S": .9524, "T": .7619, "U": 1.0476, "V": .8571, "W": 1.1429,
      "X": .9524, "Y": .8571, "Z": .9524, "[": .6667, "\\": .6667, "]": .6667, "^": .5714, "_": .7619, "`": .381,
      "a": .9048, "b": .9048, "c": .8571, "d": .9048, "e": .8571, "f": .5714, "g": .9048, "h": .9048, "i": .4762,
      "j": .4762, "k": .8095, "l": .5238, "m": 1.3333, "n": .9048, "o": .9048, "p": .9048, "q": .9048, "r": .619,
      "s": .8095, "t": .5714, "u": .9048, "v": .7619, "w": 1.0476, "x": .8095, "y": .7619, "z": .8095, "{": .6667,
      "|": .9524, "}": .6667, "~": .7143, " ": .7619, "µ": 1.0476, "Ω": 1.1429, "°": .7619, "²": .7619, "³": .7619,
      "–": .5714, "—": 1.1429, "·": .7619, "…": 1.4286, "’": .4762, "“": .7619, "”": .7619, "‘": .4762, "½": 1.0476}
_W.update({str(d): .9524 for d in range(10)})
_WIDE = 1.2381     # symbols (≤ ≥ ± × → − • and the like) and any character not measured
LINE = 1.61        # line pitch / font size
FIT = 0.95         # wrap at this share of the inner width, so KiCad never wraps a line again

FONT = 1.5         # body text of both columns, mm
HEAD = 2.54        # column headings, mm
NOTE_FONT = 1.27   # the design note keeps the size it has everywhere
LEFT_W = 80        # Function column width, grid (102 mm, about 70 characters a line)
COLS = (13, 76, 16)  # table: ID, requirement, check, grid (133 mm)
GAP = 6            # between columns, grid
X0, Y0 = 9, 10     # top-left of the left column, grid (11.4 mm, just inside the frame)
NOTE_MIN_W = 100   # narrowest design note, grid (127 mm)
FRAME = 10.0       # drawing-sheet border inset, mm (SCH-HIE-09)
TITLE_H = 45.0     # space kept under the right column for the title block, mm
PAPERS = (("A4", 297, 210), ("A3", 420, 297), ("A2", 594, 420), ("A1", 841, 594), ("A0", 1189, 841))
BULLET, INDENT = "• ", "   "

REQ_DIR = pathlib.Path(__file__).resolve().parents[4] / "docs" / "requirements"
_UNIT = re.compile(r"(?:[kMmµnp]?[VAWFHΩs]|mA|µA|kHz|MHz|Hz|%|°C|K|mm|mΩ|kΩ|ms|µs|ns|pF|nF|µF|mF|oz|bit|kB|MB)[.,;:)]*")
_ID = re.compile(r"\b[A-Z][A-Z0-9]*-\d+[A-Z]?\b")


def width(s, size):
    return sum(_W.get(c, _WIDE) for c in s) * size


def margin(size):
    return round(0.75 * size, 4)


def wrap(text, w_mm, size):
    """Lines of `text` that fit `w_mm`. Each source line is a paragraph; one starting with '- ' is a bullet whose
    continuation lines hang under its text."""
    out = []
    for para in text.split("\n"):
        if not para.strip():
            out.append("")
            continue
        first, rest = (BULLET, INDENT) if para.startswith("- ") else ("", "")
        words = []
        for word in (para[2:] if first else para).split():
            if words and _UNIT.fullmatch(word) and re.search(r"\d$", words[-1]):
                words[-1] += " " + word  # a value and its unit stay on one line
            else:
                words.append(word)
        line = first + words[0]
        for word in words[1:]:
            if width(line + " " + word, size) <= w_mm:
                line += " " + word
            else:
                out.append(line)
                line = rest + word
        out.append(line)
    return out


def box(text, w_mm, size):
    """(wrapped text, height mm) of a text box `w_mm` wide."""
    lines = wrap(text, (w_mm - 2 * margin(size)) * FIT, size)
    return "\n".join(lines), round(len(lines) * LINE * size + 2 * margin(size), 2)


_requirements = None


def requirements():
    """{ID: (summary, check, file name)} from every requirement table with a Summary column."""
    global _requirements
    if _requirements is None:
        _requirements = {}
        for f in sorted(REQ_DIR.glob("REQ-*.md")):
            cols = None
            for line in f.read_text(encoding="utf-8").splitlines():
                cells = [c.strip() for c in line.strip().strip("|").split("|")] if line.startswith("|") else None
                if not cells:
                    cols = None
                elif cells[:2] == ["ID", "Summary"]:
                    cols = {c: i for i, c in enumerate(cells)}
                elif cols and _ID.fullmatch(cells[0]):
                    _requirements[cells[0]] = (_plain(cells[cols["Summary"]]), _plain(cells[cols["Check"]]), f.name)
    return _requirements


def _plain(s):
    return re.sub(r"\[([^]]*)\]\([^)]*\)", r"\1", s).replace("**", "").replace("`", "")


def _bbox(page):
    """Extent of everything on the page but the design note, grid units."""
    xs, ys = [], []

    def add(x, y):
        xs.append(x)
        ys.append(y)

    def text(s, x, y, justify, size=1.27):
        w = width(s, size) / G
        x1 = x if justify == "left" else x - w if justify == "right" else x - w / 2
        add(x1, y - 1)
        add(x1 + w, y + 1)

    for a, b in page.wires:
        add(*a)
        add(*b)
    for p in page.junctions + page.no_connects:
        add(*p)
    for p in page.parts:
        add(*p.at)
        for pt in p.symbol.body(p.unit):
            add(*p.to_sheet(*pt))
        for n, _, _ in p.symbol.pins(p.unit):
            add(*p.pin(n))
        if p.lib_text:
            add(p.at[0] - 3, p.at[1] - 3)
            add(p.at[0] + 3, p.at[1] + 3)
        for f, (x, y, j) in p.text.items():
            text({"Reference": p.ref, "Value": p.value}.get(f, ""), x, y, j)
    for s, (x, y), rot in page.labels:
        text(s, x, y, "right" if rot == 180 else "left")
    for s, (x, y), _, rot in page.hlabels:
        text(s, x + (-2 if rot == 180 else 2), y, "right" if rot == 180 else "left")
    for s in page.sheets:
        add(*s.at)
        add(s.at[0] + s.size[0], s.at[1] + s.size[1])
    for _, at, size, _ in page.notes[1:]:
        add(*at)
        add(at[0] + size[0], at[1] + size[1])
    return min(xs) - 1, min(ys) - 1, max(xs) + 1, max(ys) + 1


def _shift(page, dx, dy):
    def mv(p):
        return (p[0] + dx, p[1] + dy)

    page.wires = [(mv(a), mv(b)) for a, b in page.wires]
    page.junctions = [mv(p) for p in page.junctions]
    page.no_connects = [mv(p) for p in page.no_connects]
    for p in page.parts:
        p.at = mv(p.at)
        p.text = {f: (x + dx, y + dy, j) for f, (x, y, j) in p.text.items()}
    page.labels = [(s, mv(p), r) for s, p, r in page.labels]
    page.hlabels = [(s, mv(p), sh, r) for s, p, sh, r in page.hlabels]
    for s in page.sheets:
        s.at = mv(s.at)
    page.notes = page.notes[:1] + [(t, mv(at), size, f) for t, at, size, f in page.notes[1:]]


def _table(page):
    """Rows [ID, summary, check] for the requirement IDs in the design note, and the files they come from."""
    note = page.notes[0][0]
    m = re.search(r"^Requirements:(.*)$", note, re.M)
    reqs = requirements()
    ids = [i for i in dict.fromkeys(_ID.findall(m[1] if m else "")) if not i.startswith("REQ-")]
    missing = [i for i in ids if i not in reqs]
    if not ids or missing:
        raise KeyError(f"{page.stem}: no Summary in docs/requirements for {missing or 'any requirement'}")
    return [[i, reqs[i][0], reqs[i][1]] for i in ids], list(dict.fromkeys(reqs[i][2] for i in ids))


def layout(page, function):
    if getattr(page, "laid_out", False):
        raise ValueError(f"{page.stem}: side columns placed twice")
    page.laid_out = True
    note_text = page.notes[0][0]
    x0, y0, x1, y1 = _bbox(page)
    cw = max(math.ceil(x1 - x0), NOTE_MIN_W)
    cx = X0 + LEFT_W + GAP

    # design note on top of the circuit, as wide as the circuit
    _, nh_mm = box(note_text, cw * G, NOTE_FONT)
    nh = math.ceil(nh_mm / G) + 1
    page.notes[0] = (note_text, (cx, Y0), (cw, nh), NOTE_FONT)
    _shift(page, cx - math.floor(x0), Y0 + nh + 4 - math.floor(y0))
    centre_bottom = (Y0 + nh + 4 + (y1 - y0)) * G

    # left column: heading, then the Function text
    head = HEAD * LINE
    fn_text, fn_h = box(function, LEFT_W * G, FONT)
    page.texts.append(("Function", (X0 * G, Y0 * G), HEAD))
    page.mm_notes.append((fn_text, (X0 * G, round(Y0 * G + head, 2)), (LEFT_W * G, fn_h), FONT))
    left_bottom = Y0 * G + head + fn_h

    # right column: heading, table, legend
    rows, files = _table(page)
    rows = [["ID", "Requirement (summary)", "Check"]] + rows
    widths = [c * G for c in COLS]
    cells, heights = [], []
    for row in rows:
        wrapped = [box(t, w, FONT) for t, w in zip(row, widths)]
        cells.append([t for t, _ in wrapped])
        heights.append(max(h for _, h in wrapped))
    legend, leg_h = box(f"Full text: docs/requirements/{', '.join(files)}. Check: CALC = asserted in hw/calc, "
                        "CI = script or ERC in CI, HR = human review.", sum(widths), FONT)
    right_h = head + sum(heights) + 1.0 + leg_h
    right_w = sum(widths)

    need_w = (cx + cw + GAP) * G + right_w + FRAME + 1
    need_h = max(left_bottom, centre_bottom) + FRAME + 2
    for paper, pw, ph in PAPERS:
        if pw >= need_w and ph >= need_h and ph >= Y0 * G + right_h + TITLE_H + FRAME:
            break
    else:
        raise ValueError(f"{page.stem}: sheet does not fit A0")
    page.paper = paper
    rx = round(pw - FRAME - 1 - right_w, 2)
    ry = Y0 * G
    page.texts.append(("Requirements", (rx, ry), HEAD))
    page.tables.append(((rx, round(ry + head, 2)), widths, heights, cells, FONT))
    page.mm_notes.append((legend, (rx, round(ry + head + sum(heights) + 1.0, 2)), (right_w, leg_h), FONT))

"""S-expression reader and KiCad-style writer. A node is a list whose first item is its head symbol.

Atoms: `Str` is written quoted, a plain `str` bare (a keyword like `yes` or `input`), numbers in mm
rounded to 4 decimals. The reader mirrors hw/tools/schcheck/schcheck/sexpr.py (kept separate so each
tool stands alone)."""
import re

_TOKEN = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))', re.S)
_ESC = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}


class Str(str):
    """A quoted string atom."""


def _unescape(s):
    return re.sub(r"\\(.)", lambda m: _ESC.get(m.group(1), m.group(1)), s)


def parse(text):
    stack, cur = [], []
    pos, end = 0, len(text)
    while pos < end:
        m = _TOKEN.match(text, pos)
        if not m or m.end() == pos:
            if text[pos:].strip():
                raise ValueError(f"bad S-expression near offset {pos}")
            break
        pos = m.end()
        if m.group(1):
            stack.append(cur)
            cur = []
        elif m.group(2):
            done, cur = cur, stack.pop()
            cur.append(done)
        elif m.group(3) is not None:
            cur.append(Str(_unescape(m.group(3))))
        else:
            cur.append(m.group(4))
    if stack:
        raise ValueError("unbalanced parentheses")
    return cur[0]


def child(node, head):
    for c in node[1:]:
        if isinstance(c, list) and c and c[0] == head:
            return c
    return None


def children(node, head):
    return [c for c in node[1:] if isinstance(c, list) and c and c[0] == head]


# ---------------------------------------------------------------- writer
def num(x):
    """mm value as KiCad writes it: at most 4 decimals, no trailing zeros, no '-0'."""
    s = f"{round(float(x), 4):.4f}".rstrip("0").rstrip(".")
    return "0" if s in ("-0", "") else s


def _atom(a):
    if isinstance(a, Str):
        return '"' + a.replace("\\", "\\\\").replace('"', '\\"').replace("\n", "\\n") + '"'
    if isinstance(a, bool):
        return "yes" if a else "no"
    if isinstance(a, (int, float)):
        return num(a)
    return a


def dump(node, depth=0):
    """KiCad layout: a node of atoms only stays on one line; otherwise its leading atoms share the head's
    line and every sub-list goes on its own line, one tab deeper. `pts` keeps its xy points on one line."""
    tab = "\t" * depth
    atoms, lists = [], []
    for c in node:
        if isinstance(c, list):
            lists.append(c)
        elif lists:
            raise ValueError(f"atom {c!r} after a sub-list in ({node[0]} ...)")
        else:
            atoms.append(c)
    head = "(" + " ".join(_atom(a) for a in atoms)
    if not lists:
        return tab + head + ")"
    if node[0] == "pts":
        return f"{tab}{head}\n{tab}\t" + " ".join(dump(c).strip() for c in lists) + f"\n{tab})"
    body = "\n".join(dump(c, depth + 1) for c in lists)
    return f"{tab}{head}\n{body}\n{tab})"

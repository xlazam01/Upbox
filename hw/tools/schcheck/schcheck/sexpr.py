"""Minimal S-expression reader for KiCad files. A node is a list whose first item is its head symbol."""
import re

_TOKEN = re.compile(r'\s*(?:(\()|(\))|"((?:[^"\\]|\\.)*)"|([^\s()"]+))', re.S)
_ESC = {"n": "\n", "t": "\t", '"': '"', "\\": "\\"}


class Str(str):
    """A quoted string atom, so "1" and 1 stay distinguishable."""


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


def children(node, head):
    return [c for c in node[1:] if isinstance(c, list) and c and c[0] == head]


def child(node, head):
    for c in node[1:]:
        if isinstance(c, list) and c and c[0] == head:
            return c
    return None


def value(node, head, default=None):
    c = child(node, head)
    return c[1] if c is not None and len(c) > 1 else default


def xy(node, head="at"):
    """(at x y [angle]) -> (x, y, angle)."""
    c = child(node, head)
    if c is None:
        return None
    nums = [float(v) for v in c[1:4]]
    return (nums[0], nums[1], nums[2] if len(nums) > 2 else 0.0)


def has_flag(node, flag):
    """True for a bare atom like `hide`, or a child like `(hide yes)`."""
    for c in node[1:]:
        if c == flag:
            return True
        if isinstance(c, list) and c and c[0] == flag:
            return len(c) == 1 or c[1] in ("yes", "true")
    return False

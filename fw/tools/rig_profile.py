# SPDX-License-Identifier: GPL-3.0-or-later
"""Rig Profile files (docs/PROFILES.md section 2). `upbox.py profile` uses this module; it needs no box.

The files are byte for byte those of the .NET library (sw/protocol/dotnet/UpBox.Protocol/RigProfile.cs).
`known` is always the list that UpBox.settings() reads from the box: this module knows no keys.
"""
import json
import os
import uuid
import zlib
from dataclasses import dataclass, replace
from pathlib import Path

FIELDS = ("format", "format_version", "name", "revision", "notes", "settings", "host")
# A file must stay free of box data also when no box is there to tell the scope of a key.
BOX_KEYS = ("box.", "cal.", "fan.")
NOT_IN_TEXT = ",#:|"
MAX_NAME, MAX_DEPTH = 24, 64


class ProfileError(Exception):
    """A Rig Profile, or a file that should be one, is refused."""


class Number(str):
    """A JSON number, spelled as in the file: 12.50 in `host` stays so. A text is a plain str."""


def whole(value):
    """The int, or None. Only the usual spelling counts, because the CRC is made of the text."""
    try:
        n = int(value) if type(value) is Number else None
    except ValueError:
        return None
    return n if n is not None and str(n) == value and -2**31 <= n < 2**31 else None


def why_not_text(text):
    ok = all(" " <= c <= "~" and c not in NOT_IN_TEXT for c in text)
    return None if ok else "only plain ASCII characters without , # : | are possible"


def check_entry(key, value):
    if key.startswith(BOX_KEYS):
        raise ProfileError(f"{key}: belongs to the box, not to a Rig Profile")
    if not key or "=" in key or why_not_text(key):
        raise ProfileError(f'"{key}": is not a possible key')
    if type(value) is str:
        if why := why_not_text(value):
            raise ProfileError(f"{key}: {why}")
    elif whole(value) is None:
        raise ProfileError(f"{key}: must be a whole number or a text")


def why_not(info, value):
    """What is wrong with the value of a setting that the box has, None if the box takes it."""
    if info["scope"] == "B":
        return "belongs to the box, not to a Rig Profile"
    if info["type"] in ("i", "b"):
        size, unit = whole(value), ""
        if size is None:
            return "must be a whole number"
    elif info["type"] == "t":
        if type(value) is not str:
            return "must be a text"
        size, unit = len(value), " characters"
    else:
        return None  # a kind of newer firmware, which checks it itself
    low, high = whole(Number(info["min"])), whole(Number(info["max"]))
    if (low is not None and size < low) or (high is not None and size > high):
        return f"{value} is not possible, only {info['min']} to {info['max']}{unit}"
    return None


def profile_keys(known):
    return {s["key"]: s for s in known if s["scope"] == "P"}


def from_box(known, values):
    """The Rig Profile settings among the `:51` answers of a box, checked."""
    settings = {}
    for key, info in profile_keys(known).items():
        value = Number(values[key]) if info["type"] in ("i", "b") else values[key]
        if why := why_not(info, value):
            raise ProfileError(f"{key}: {why}")
        check_entry(key, value)
        settings[key] = value
    return settings


def with_defaults(settings, known):
    return {**{key: info["default"] for key, info in profile_keys(known).items()}, **settings}


def crc(settings, known):
    """As in `:57#`: all profile settings of the firmware, missing ones with their default."""
    full = with_defaults(settings, known)
    text = "".join(f"{key}={full[key]}\n" for key in sorted(profile_keys(known)))
    return f"{zlib.crc32(text.encode('ascii')):08X}"


def differences(before, after, known):
    """(key, before, after) of the settings that differ. A missing one counts as its default, None if it has none."""
    before, after = with_defaults(before, known), with_defaults(after, known)
    keys = sorted(before.keys() | after.keys())
    return [(k, before.get(k), after.get(k)) for k in keys if before.get(k) != after.get(k)]


@dataclass(frozen=True)
class RigProfile:
    name: str
    revision: int
    notes: str
    settings: dict
    host: dict

    def __post_init__(self):
        if not 1 <= len(self.name) <= MAX_NAME:
            raise ProfileError(f"name: must have 1 to {MAX_NAME} characters")
        if why := why_not_text(self.name):
            raise ProfileError(f"name: {why}")

    def with_settings(self, settings, known):
        """New values from a box. The revision goes up by 1 if one changed; settings the box does not know are kept."""
        for info in known:
            if info["scope"] == "B" and info["key"] in self.settings:
                raise ProfileError(f"{info['key']}: belongs to the box, not to a Rig Profile")
        settings = {**self.settings, **settings}
        changed = bool(differences(self.settings, settings, known))
        return replace(self, settings=settings, revision=self.revision + changed)

    def check(self, known):
        """(problems, missing keys, unknown keys) for this firmware. With a problem it must not be loaded."""
        infos = {s["key"]: s for s in known if s["scope"] in ("P", "B")}
        problems = [f"{k}: {why}" for k, v in sorted(self.settings.items()) if k in infos and (why := why_not(infos[k], v))]
        return (problems, [k for k in sorted(profile_keys(known)) if k not in self.settings],
                [k for k in sorted(self.settings) if k not in infos])

    def to_bytes(self):
        values = ("upbox-profile", Number(1), self.name, Number(self.revision), self.notes,
                  dict(sorted(self.settings.items())), self.host)
        return (dump(dict(zip(FIELDS, values))) + "\n").encode("utf-8")


def dump(value, new_line="\n"):
    """json.dumps(value, indent=2, ensure_ascii=False), but a Number keeps its spelling."""
    inner = new_line + "  "
    if isinstance(value, dict) and value:
        members = (f"{json.dumps(k, ensure_ascii=False)}: {dump(v, inner)}" for k, v in value.items())
        return "{" + inner + ("," + inner).join(members) + new_line + "}"
    if isinstance(value, list) and value:
        return "[" + inner + ("," + inner).join(dump(v, inner) for v in value) + new_line + "]"
    return str(value) if type(value) is Number else json.dumps(value, ensure_ascii=False)


def parse(data):
    """The profile in the bytes of a file. ProfileError names the line or the key."""
    def unique(pairs):
        members = dict(pairs)
        if len(members) < len(pairs):
            keys = [k for k, _ in pairs]
            raise ProfileError(f'"{next(k for k in keys if keys.count(k) > 1)}" is there twice')
        return members

    def no_constant(name):
        raise ProfileError(f"{name} is not a JSON value")

    def check_tree(value, depth=0):
        if depth > MAX_DEPTH:
            raise ProfileError("too many levels")
        if type(value) is str and any("\ud800" <= c <= "\udfff" for c in value):
            raise ProfileError("a text holds half a character")
        for part in [*value, *value.values()] if isinstance(value, dict) else value if isinstance(value, list) else ():
            check_tree(part, depth + 1)

    try:
        # Windows editors put a byte order mark in front
        top = json.loads(data.decode("utf-8").lstrip("\ufeff"), parse_int=Number, parse_float=Number,
                         parse_constant=no_constant, object_pairs_hook=unique)
    except UnicodeDecodeError as e:
        raise ProfileError(f"line {1 + data[:e.start].count(10)}: the file is not UTF-8 text") from None
    except json.JSONDecodeError as e:
        raise ProfileError(f"line {e.lineno}: {e.msg}") from None
    except RecursionError:
        raise ProfileError("too many levels") from None
    check_tree(top)

    # the version first: the rules below are those of version 1
    if not isinstance(top, dict) or top.get("format") != "upbox-profile":
        raise ProfileError("this is not a Rig Profile")
    version = top.get("format_version")
    if type(version) is not Number or version != "1":
        raise ProfileError("format_version: this program knows only version 1. Update the program")
    for name in top:
        if name not in FIELDS:
            raise ProfileError(f"{name}: a Rig Profile has no such field")
    for name in FIELDS:
        if name not in top:
            raise ProfileError(f"{name}: is missing")
    for name, kind, what in (("name", str, "a text"), ("notes", str, "a text"), ("settings", dict, "an object"),
                             ("host", dict, "an object")):
        if type(top[name]) is not kind:
            raise ProfileError(f"{name}: must be {what}")
    revision = whole(top["revision"])
    if revision is None or revision < 1:
        raise ProfileError("revision: must be a whole number from 1")
    for key, value in top["settings"].items():
        check_entry(key, value)
    return RigProfile(top["name"], revision, top["notes"], top["settings"], top["host"])


def read(path):
    try:
        return parse(Path(path).read_bytes())
    except ProfileError as e:
        raise ProfileError(f"{path}: {e}") from None


def write(path, profile):
    """Writes under a temporary name and renames, so nobody ever sees half a file. False: the file holds it already,
    perhaps with other line ends, which git may give it."""
    path, data = Path(path), profile.to_bytes()
    if path.exists():
        try:
            if read(path).to_bytes() == data:
                return False
        except ProfileError:
            pass
    temporary = path.with_name(f"{path.name}.{uuid.uuid4().hex}.tmp")
    try:
        with open(temporary, "xb") as f:
            f.write(data)
            f.flush()
            os.fsync(f.fileno())
        os.replace(temporary, path)
    finally:
        temporary.unlink(missing_ok=True)  # nothing is there after a success
    return True

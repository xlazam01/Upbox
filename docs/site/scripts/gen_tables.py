# SPDX-License-Identifier: CC-BY-SA-4.0
"""Writes the pages with every setting and every error code from what the firmware and the software use.

  python docs/site/scripts/gen_tables.py           write the pages
  python docs/site/scripts/gen_tables.py --check   fail if a page is out of date (CI)

Settings: keys, ranges and defaults come from the firmware's table, the descriptions from docs/PROFILES.md.
Error codes: numbers from the shared C++ header, names and uses from docs/PROTOCOL.md, messages from the .NET library.
A setting or code that one source has and another lacks stops the run.
"""
import re
import sys
from pathlib import Path

REPO = Path(__file__).resolve().parents[3]
sys.path.insert(0, str(REPO / "fw/tools"))
from check_settings import expand, table_rows  # noqa: E402  (the reader of the firmware's table)

PAGES = REPO / "docs/site/src/content/docs/technical"
GITHUB = "https://github.com/xlazam01/Upbox/blob/main/"
SOURCES = {
    "table": "fw/lib/upbox_control/src/upbox/settings_table.inc",
    "profiles": "docs/PROFILES.md",
    "protocol": "docs/PROTOCOL.md",
    "codes": "sw/protocol/cpp/src/upbox/frame.h",
    "messages": "sw/protocol/dotnet/UpBox.Protocol/BoxError.cs",
}


class Problem(Exception):
    pass


def read(name):
    return (REPO / SOURCES[name]).read_text(encoding="utf-8")


def cells(line):
    return [c.strip() for c in line.strip().strip("|").split("|")]


def without_approvals(text):
    """Drops the parentheses that only record who approved a rule and when."""
    out, i = [], 0
    while i < len(text):
        if text[i] == "(":
            depth, j = 0, i
            while j < len(text):
                depth += {"(": 1, ")": -1}.get(text[j], 0)
                if depth == 0:
                    break
                j += 1
            if "MartinLaza" in text[i:j + 1]:
                while out and out[-1] == " ":
                    out.pop()
                i = j + 1
                continue
        out.append(text[i])
        i += 1
    result = "".join(out)
    if "MartinLaza" in result:
        raise Problem(f"a name is left in: {result!r}")
    return result


def absolute_links(text):
    """Links of a file in docs/, made to work from the site."""
    def link(m):
        target = m[1]
        if target.startswith(("http", "#")):
            return m[0]
        path = target[3:] if target.startswith("../") else "docs/" + target
        return f"]({GITHUB}{path})"
    return re.sub(r"\]\(([^)]+)\)", link, text)


def descriptions(profiles):
    """key -> (meaning, range cell) from the two tables of PROFILES."""
    out, inside = {}, False
    for line in profiles.splitlines():
        if line.startswith("### "):
            inside = line.startswith(("### Rig Profile", "### Box Setting"))
        if inside and line.startswith("| `"):
            row = cells(line)
            meaning = absolute_links(without_approvals(row[3] if len(row) > 3 else ""))
            for name in re.findall(r"`([^`]+)`", row[0]):
                for key in expand(name):
                    out[key] = (meaning, row[1])
    return out


def family(key):
    """`po.2.boot` -> (`po.n.boot`, 2), `box.name` -> (`box.name`, None)."""
    m = re.search(r"\.(\d)(?=\.|$)", key)
    return (key[:m.start()] + ".n" + key[m.end():], int(m[1])) if m else (key, None)


def unit(range_cell):
    m = re.search(r"\d\s*[–-]\s*−?\d[\d ]*\s*(.*)$", range_cell)
    text = m[1].strip().strip("()") if m else ""
    return f"× {text}" if text.startswith("0.") else text


def settings_rows(table, texts):
    """One row per family of channels that are alike, in the order of the firmware's table."""
    missing = sorted(set(table) - set(texts))
    extra = sorted(set(texts) - set(table))
    if missing or extra:
        raise Problem(f"not in PROFILES: {missing}; not in the firmware: {extra}")
    rows = {}
    for key, (scope, kind, low, high, default) in table.items():
        name, channel = family(key)
        meaning, range_cell = texts[key]
        same = (scope, name, kind, low, high, default, meaning, unit(range_cell))
        rows.setdefault(same, []).append((channel, key))
    out = []
    for (scope, name, kind, low, high, default, meaning, units), members in rows.items():
        channels = [c for c, _ in members if c is not None]
        if len(members) == 1:
            label = f"`{members[0][1]}`"
        else:
            label = f"`{name}`<br>n = {', '.join(map(str, channels))}"
        if kind == "Text":
            limits, start = f"{low}–{high} characters", "empty"
        elif kind == "Bool":
            limits, start = "0/1", str(default)
        else:
            limits, start = f"{low}–{high} {units}".rstrip(), str(default)
        about = f"Range {limits}, default {start}"
        out.append((scope, label, f"{meaning}<br>{about}" if meaning else about))
    return out


def page(title, description, sources, body):
    links = ", ".join(f"[{Path(SOURCES[s]).name}]({GITHUB}{SOURCES[s]})" for s in sources)
    return (f"---\ntitle: {title}\ndescription: {description}\neditUrl: false\n---\n\n"
            "<!-- Generated by docs/site/scripts/gen_tables.py. Do not edit: change the source and run the script. -->\n\n"
            f"{body}\n\n*Generated from {links}.*\n")


def settings_page():
    table = table_rows(read("table"))
    profiles = read("profiles")
    rows = settings_rows(table, descriptions(profiles))
    body = [f"The box has {len(table)} settings, each with a key. Settings of the **Rig Profile** describe your rig "
            "and move with it. **Box Settings** describe one box and stay in it.",
            "`n` in a key stands for the channel number. Channels of the Extension Module are listed too, "
            "although there is no Extension Module yet. Settings for motors and the cover are listed although "
            "not every function behind them is built."]
    for scope, heading in (("Profile", "Rig Profile settings"), ("Box", "Box Settings")):
        body.append(f"## {heading}\n\n| Key | Meaning |\n|---|---|\n" + "\n".join(
            "| " + " | ".join(r[1:]) + " |" for r in rows if r[0] == scope))
    rules = re.search(r"^Rules between settings.*$", profiles, re.M)
    if not rules:
        raise Problem("PROFILES has no 'Rules between settings' line")
    text = without_approvals(rules[0]).removeprefix("Rules between settings, ")
    body.append("## Rules between settings\n\n" + text[:1].upper() + text[1:])
    return page("All settings", "Every setting of the box with its range and default.",
                ("table", "profiles"), "\n\n".join(body))


def error_codes(header):
    block = re.search(r"enum class Error[^{]*\{(.*?)\};", header, re.S)
    if not block:
        raise Problem("no enum class Error in frame.h")
    return {int(n): name for name, n in re.findall(r"\bk(\w+)\s*=\s*(\d+)", block[1]) if name != "None"}


def protocol_codes(protocol):
    out, inside = {}, False
    for line in protocol.splitlines():
        if line.startswith("## "):
            inside = line.endswith("Error codes")
        if inside and re.match(r"\|\s*\**\d+", line):
            code, name, kind, use = (cells(line) + [""])[:4]
            out[int(code.strip("*"))] = (name.strip("*"), kind, use)
    return out


def messages(source):
    return {int(n): t.replace('\\"', '"') for n, t in re.findall(r'\[(\d+)\]\s*=\s*"((?:[^"\\]|\\.)*)"', source)}


def error_rows(codes, documented, texts):
    for label, other in (("PROTOCOL", documented), ("BoxError.cs", texts)):
        if set(codes) != set(other):
            raise Problem(f"error codes differ between frame.h and {label}: {sorted(set(codes) ^ set(other))}")
    return [(c, *documented[c], texts[c]) for c in sorted(codes)]


def error_page():
    rows = error_rows(error_codes(read("codes")), protocol_codes(read("protocol")), messages(read("messages")))
    body = ["The box answers a command that it cannot carry out with `ERR,<code>#`. A **rejection** appears only "
            "in that answer. A **sticky** error stays in the status until it is cleared.",
            "| Code | Error | What the app says |\n|---|---|---|\n" + "\n".join(
                f"| {c} | **{name}** ({kind}){'<br>' + use if use else ''} | {text} |"
                for c, name, kind, use, text in rows)]
    return page("All error codes", "Every error code of the box, when it appears and what the app says.",
                ("codes", "protocol", "messages"), "\n\n".join(body))


def main(args):
    check, stale = "--check" in args, []
    for name, text in (("settings.md", settings_page()), ("error-codes.md", error_page())):
        path = PAGES / name
        old = path.read_text(encoding="utf-8").replace("\r\n", "\n") if path.exists() else None
        if old == text:
            continue
        if check:
            stale.append(name)
        else:
            path.parent.mkdir(parents=True, exist_ok=True)
            path.write_text(text, encoding="utf-8", newline="\n")
            print("wrote", path.relative_to(REPO).as_posix())
    if stale:
        print(f"out of date: {', '.join(stale)}. Run: python docs/site/scripts/gen_tables.py, and commit.")
        return 1
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main(sys.argv[1:]))
    except Problem as problem:
        sys.exit(f"gen_tables: {problem}")

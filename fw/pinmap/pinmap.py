# SPDX-License-Identifier: GPL-3.0-or-later
"""UpBox pin map tool (ADR 0009): checks UpBox.ioc and board_pins.toml against ST's pin data and generates the
firmware pin header and the MCU pin list for the schematic generator.

    python fw/pinmap/pinmap.py           # check, then write the generated files
    python fw/pinmap/pinmap.py --check   # check, and fail if a generated file is out of date (CI)
    python fw/pinmap/pinmap.py --netlist NET.xml   # compare hw/pins/mcu_pins.json with U801's nets in a schematic
"""
import json
import pathlib
import re
import sys
import tomllib
import xml.etree.ElementTree as ET

HERE = pathlib.Path(__file__).resolve().parent
ROOT = HERE.parent.parent
IOC = HERE / "UpBox.ioc"
BOARD = HERE / "board_pins.toml"
ST = HERE / "st"
G0B1_XML = ST / "STM32G0B1R(B-C-E)Tx.xml"
G0B0_XML = ST / "STM32G0B0RETx.xml"
GPIO_XML = ST / "GPIO-STM32G0Bx_gpio_v1_0_Modes.xml"
HEADER = ROOT / "fw" / "include" / "upbox_pins.h"
PIN_LIST = ROOT / "hw" / "pins" / "mcu_pins.json"

NS = {"m": "http://dummy.com"}
# Peripherals the STM32G0B0 lacks; firmware never uses them (ADR 0010)
FORBIDDEN = ("TIM2_", "LPUART", "LPTIM", "COMP", "FDCAN", "UCPD", "CRS")
# Pins that must never be assigned (ADR 0010): PF2 shares pin 12 with NRST; the PA9/PA10 remap breaks the G0B0
NEVER = ("PF2-NRST", "PA9 [PA11]", "PA10 [PA12]")
WEAK = ("PC13", "PC14-OSC32_IN (PC14)", "PC15-OSC32_OUT (PC15)")  # low drive: slow inputs only
INPUT_SIGNALS = ("GPXTI", "GPIO_Input", "GPIO_Analog")
# CubeMX names some signals differently from the pin data
ALIASES = {"COMP_DAC11_group": "DAC1_OUT1"}
POWER_NETS = ("+12V_EXT", "+3V3", "GND")


def parse_ioc(path=IOC):
    """The .ioc as {key: value}, with CubeMX's escapes ('\\ ', '\\:') removed."""
    kv = {}
    for line in pathlib.Path(path).read_text(encoding="utf-8").splitlines():
        if not line or line.startswith("#"):
            continue
        k, _, v = line.partition("=")
        kv[k.replace("\\ ", " ")] = v.replace("\\:", ":")
    return kv


def ioc_pins(kv):
    """{pin name: {"signal", "label", "mode"}} for every real pin in the .ioc."""
    names = [kv[f"Mcu.Pin{i}"] for i in range(int(kv["Mcu.PinsNb"]))]
    return {n: {"signal": kv.get(f"{n}.Signal"), "label": kv.get(f"{n}.GPIO_Label"), "mode": kv.get(f"{n}.Mode")}
            for n in names if not n.startswith("VP_")}


def normalise(signal):
    signal = ALIASES.get(signal, signal)
    if signal.startswith("S_"):
        signal = signal[2:]
    if signal.startswith("GPXTI") or signal in ("GPIO_Output", "GPIO_Input", "GPIO_Analog"):
        return "GPIO"
    return signal


def display(signal):
    """The signal as the generated files show it: CubeMX's own names replaced by the pin data's."""
    return ALIASES.get(signal, signal)


def load_st(path):
    """{pin name: (position, type, set of signals)} from an ST pin data file."""
    root = ET.parse(path).getroot()
    return {p.get("Name"): (int(p.get("Position")), p.get("Type"), {s.get("Name") for s in p.findall("m:Signal", NS)})
            for p in root.findall("m:Pin", NS)}


def load_af(path=GPIO_XML):
    """{(short pin name, signal): AF number} from ST's GPIO modes file."""
    root = ET.parse(path).getroot()
    out = {}
    for pin in root.findall("m:GPIO_Pin", NS):
        for sig in pin.findall("m:PinSignal", NS):
            v = sig.find("m:SpecificParameter[@Name='GPIO_AF']/m:PossibleValue", NS)
            if v is not None:
                out[(pin.get("Name"), sig.get("Name"))] = int(re.match(r"GPIO_AF(\d+)_", v.text).group(1))
    return out


def short(pin):
    return re.match(r"P[A-F]\d+", pin).group(0)


def load_board(path=BOARD):
    with open(path, "rb") as f:
        return tomllib.load(f)


def check(kv, board, g0b1, g0b0):
    """Every rule of ADR 0009 / ADR 0010 on the pin map. Returns a list of error strings (empty = pass)."""
    errors = []
    pins = ioc_pins(kv)
    if not kv.get("MxCube.Version"):
        errors.append("the .ioc records no MxCube.Version")
    labels = {}
    for name, p in pins.items():
        sig, label = p["signal"], p["label"]
        if name in NEVER:
            errors.append(f"{name} must never be assigned (ADR 0010)")
            continue
        if sig is None:
            errors.append(f"{name} has no signal")
            continue
        if label:
            if label in labels:
                errors.append(f"label {label} on both {labels[label]} and {name}")
            labels[label] = name
        extra = board.get("mcu", {}).get(label, {}) if label else {}
        sigs = [normalise(sig)] + list(extra.get("alt", []))
        for part, st, overrides in (("STM32G0B1", g0b1, {}), ("STM32G0B0", g0b0, {normalise(sig): extra.get("g0b0")})):
            if name not in st:
                errors.append(f"{name} is not a pin of the {part} LQFP64")
                continue
            for s in sigs:
                s = overrides.get(s) or s
                if s not in st[name][2]:
                    errors.append(f"{name} ({label}): {s} is not available on this pin of the {part}")
        for s in sigs:
            if s.startswith(FORBIDDEN) and not extra.get("g0b0"):
                errors.append(f"{name} ({label}): {s} is a peripheral the STM32G0B0 lacks (ADR 0010)")
        m = re.match(r"GPXTI(\d+)$", sig)
        if m and int(m.group(1)) != int(short(name)[2:]):
            errors.append(f"{name}: {sig} does not match the pin number")
        if name in WEAK and not sig.startswith(INPUT_SIGNALS):
            errors.append(f"{name} is a weak pin; use it for slow inputs only, not {sig}")
    for label in board.get("mcu", {}):
        if label not in labels:
            errors.append(f"board_pins.toml [mcu.{label}] names no .ioc label")
    errors += check_link(board.get("link", {}), labels)
    return errors


def check_link(link, labels):
    errors = []
    pins = {int(k): v for k, v in link.items() if k.isdigit()}
    if sorted(pins) != list(range(1, 41)):
        return ["the link must list pins 1-40"]
    counts = {n: list(pins.values()).count(n) for n in POWER_NETS}
    if counts != {"+12V_EXT": 8, "+3V3": 2, "GND": 12}:
        errors.append(f"the link must carry 8 x +12V_EXT, 2 x +3V3, 12 x GND (#40), not {counts}")
    for n, net in pins.items():
        if net not in POWER_NETS and net not in labels:
            errors.append(f"link pin {n}: {net} is not an MCU label in the .ioc")
        if net == "+12V_EXT":
            for other in (n - 2, n + 2, n + 1 if n % 2 else n - 1):
                if pins.get(other) not in (None, "+12V_EXT", "GND"):
                    errors.append(f"link pin {n} (+12V_EXT) is next to {other} ({pins[other]}) (#40)")
    return errors


def ident(label):
    return "k" + "".join(w.capitalize() for w in label.split("_"))


def gen_header(kv, board, af):
    pins = ioc_pins(kv)
    out = [
        "// SPDX-License-Identifier: GPL-3.0-or-later",
        "// Generated by fw/pinmap/pinmap.py from UpBox.ioc and board_pins.toml (ADR 0009). Do not edit.",
        "#pragma once",
        "",
        "#include <cstdint>",
        "",
        "namespace upbox::pins {",
        "",
        "enum class Port : std::uint8_t { A, B, C, D, F };",
        "",
        "struct Pin {",
        "  Port port;",
        "  std::uint8_t number;",
        "};",
        "",
        "// MCU pins: label, then pin, signal, and the alternate function or ADC channel where one applies.",
    ]
    for name, p in sorted(pins.items(), key=lambda x: (x[1]["label"] or "~", x[0])):
        if not p["label"]:
            continue
        s = short(name)
        sig = normalise(p["signal"])
        out.append(f"inline constexpr Pin {ident(p['label'])}{{Port::{s[1]}, {int(s[2:])}}};  // {name} {display(p['signal'])}")
        if (s, sig) in af:
            out.append(f"inline constexpr std::uint8_t {ident(p['label'])}Af = {af[(s, sig)]};  // {sig}")
        for alt in board.get("mcu", {}).get(p["label"], {}).get("alt", []):
            out.append(f"inline constexpr std::uint8_t {ident(p['label'])}{ident(alt)[1:]}Af = {af[(s, alt)]};")
        m = re.match(r"ADC1_IN(\d+)$", sig)
        if m:
            out.append(f"inline constexpr std::uint8_t {ident(p['label'])}AdcChannel = {m.group(1)};")
    for key, title in (("base", "TCA6416A on the Base Unit"), ("ext", "TLA2528 on the Extension Module")):
        exp = board["expander"][key]
        out += ["", f"// {title} ({exp['part']}), internal I2C bus.", f"namespace expander_{key} {{",
                f"inline constexpr std::uint8_t kAddress = 0x{exp['address']:02X};"]
        for port, line in exp.items():
            if isinstance(line, dict) and line["dir"] != "spare":
                bit = int(port[1]) * 8 + int(port[2]) if port.startswith("P") else int(port[3:])
                out.append(f"inline constexpr std::uint8_t {ident(line['net'])} = {bit};  // {port}, {line['dir']}")
        out.append(f"}}  // namespace expander_{key}")
    out += ["", "}  // namespace upbox::pins", ""]
    return "\n".join(out)


def gen_pin_list(kv, board, g0b1):
    """Every LQFP64 position with its pin name and net, for the MCU sheet (ADR 0008)."""
    pins = ioc_pins(kv)
    by_pos = {}
    for name, (pos, typ, _) in g0b1.items():
        used = name in pins
        best = by_pos.get(pos)
        # one entry per position: the pin the .ioc uses, otherwise the I/O pin without a remap
        if best is None or used or (not best[2] and typ == "I/O" and "[" not in name and best[1] != "I/O"):
            by_pos[pos] = (name, typ, used)
    rows = []
    for pos in sorted(by_pos):
        name, typ, used = by_pos[pos]
        p = pins.get(name, {})
        extra = board.get("mcu", {}).get(p.get("label"), {})
        rows.append({"number": pos, "name": name, "type": typ, "net": p.get("label"), "signal": display(p.get("signal")),
                     "bias": extra.get("bias")})
    link = {int(k): v for k, v in board["link"].items() if k.isdigit()}
    return json.dumps({"_generated": "fw/pinmap/pinmap.py from UpBox.ioc and board_pins.toml; do not edit",
                       "mcu": kv["Mcu.CPN"], "package": kv["Mcu.Package"], "pins": rows,
                       "link": [{"pin": n, "net": link[n]} for n in sorted(link)]}, indent=1, ensure_ascii=False) + "\n"


def netlist_pins(path, ref="U801"):
    """({pin number: net} of the MCU, {net: [(ref, other net)]} of 2-pin resistors) from a kicadxml netlist.
    Net names lose their sheet path ('/mcu/TMC_UART' -> 'TMC_UART')."""
    mcu, by_ref = {}, {}
    for n in ET.parse(path).getroot().iter("net"):
        name = n.get("name").split("/")[-1]
        for nd in n.iter("node"):
            if nd.get("ref") == ref:
                mcu[int(nd.get("pin"))] = name
            by_ref.setdefault(nd.get("ref"), []).append(name)
    series = {}
    for r, nets in by_ref.items():
        if re.fullmatch(r"R\d+", r) and len(nets) == 2:
            series.setdefault(nets[0], []).append((r, nets[1]))
            series.setdefault(nets[1], []).append((r, nets[0]))
    return mcu, series


def check_netlist(rows, mcu, series):
    """Every .ioc label against the schematic net on its MCU pin, through one series resistor if there is one.
    Returns (errors, notes)."""
    errors, notes = [], []
    for row in rows:
        num, label, sch = row["number"], row["net"], mcu.get(row["number"])
        if label is None:
            if sch and not sch.startswith(("Net-(", "unconnected-")) and sch not in POWER_NETS and row["type"] == "I/O":
                notes.append(f"pin {num} {row['name']}: no .ioc label, schematic net {sch}")
            continue
        if sch == label:
            continue
        via = [r for r, other in series.get(sch, []) if other == label]
        if via:
            notes.append(f"pin {num} {row['name']}: {label} through {via[0]} (net {sch} on the pin)")
        else:
            errors.append(f"pin {num} {row['name']}: .ioc label {label}, schematic net {sch}")
    return errors, notes


def main(argv):
    if "--netlist" in argv:
        rows = json.loads(PIN_LIST.read_text(encoding="utf-8"))["pins"]
        errors, notes = check_netlist(rows, *netlist_pins(argv[argv.index("--netlist") + 1]))
        for n in notes:
            print("note:", n)
        for e in errors:
            print("ERROR:", e)
        print(f"netlist vs pin map: {len(rows)} pins, {len(errors)} mismatch(es)")
        return 1 if errors else 0
    kv, board = parse_ioc(), load_board()
    g0b1, g0b0 = load_st(G0B1_XML), load_st(G0B0_XML)
    errors = check(kv, board, g0b1, g0b0)
    for e in errors:
        print("ERROR:", e)
    if errors:
        return 1
    outputs = {HEADER: gen_header(kv, board, load_af()), PIN_LIST: gen_pin_list(kv, board, g0b1)}
    stale = []
    for path, text in outputs.items():
        current = path.read_text(encoding="utf-8") if path.exists() else None
        if current != text:
            if "--check" in argv:
                stale.append(path)
            else:
                path.parent.mkdir(parents=True, exist_ok=True)
                path.write_text(text, encoding="utf-8", newline="\n")
                print("wrote", path.relative_to(ROOT))
    for path in stale:
        print(f"ERROR: {path.relative_to(ROOT)} is out of date: run python fw/pinmap/pinmap.py and commit")
    if not stale:
        print(f"pin map OK: {len(ioc_pins(kv))} MCU pins, checked against the STM32G0B1 and STM32G0B0 pin data")
    return 1 if stale else 0


if __name__ == "__main__":
    sys.exit(main(sys.argv[1:]))

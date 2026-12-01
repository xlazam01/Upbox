"""DC copper loss of the Base Unit hand board for the power budget's heat cases (REQ-PB PB-08, PB-10).

usage: python hw/tools/copper/run.py [--board PCB] [--out DIR] [--grid MM]
Takes each case's currents from hw/calc/power_budget.copper_currents(), refills a scratch copy of the board's zones,
rasterizes the power nets (extract.py, in KiCad 10's python: KICAD_PYTHON, KICAD_CLI) and solves each net (solve.py).
Writes DIR/copper.json, which power_budget reads (it refuses a solve made at other currents), and DIR/copper_supply.png
and DIR/copper_return.png, the current per copper width in the thermal design case. About 5 minutes."""
import argparse
import hashlib
import json
import os
import shutil
import subprocess
import sys
import tempfile

import numpy as np

HERE = os.path.dirname(os.path.abspath(__file__))
ROOT = os.path.abspath(os.path.join(HERE, "..", "..", ".."))
sys.path.insert(0, os.path.join(ROOT, "hw", "calc"))
sys.path.insert(0, HERE)
import power_budget as pb  # noqa: E402
import solve  # noqa: E402

KICAD_BIN = "C:/Program Files/KiCad/10.0/bin"
KICAD_PYTHON = os.environ.get("KICAD_PYTHON", os.path.join(KICAD_BIN, "python.exe") if os.name == "nt" else "python3")
KICAD_CLI = os.environ.get("KICAD_CLI", os.path.join(KICAD_BIN, "kicad-cli.exe") if os.name == "nt" else "kicad-cli")

# The power path of the Base Unit (REQ-IP, REQ-PO): XT60 → QRP (Q201) → QOV (Q204) → shunts R201 ‖ R217 → hot-swap Q202 →
# +12V_IN → the BTS7008 switches, eFuses and J14 → OUT nets → connectors; GND back to the XT60. Pads by the schematic.
S5 = lambda ref: [f"{ref}.{p}" for p in (2, 3, 5, 6, 7)]  # noqa: E731  D2PAK-7 source pins
OUT6 = lambda ref: [f"{ref}.{p}" for p in (8, 9, 10, 12, 13, 14)]  # noqa: E731  BTS7008 OUT pins
CH = {  # switched channel: (switch, OUT net, connector)
    "Host Base": ("U1101", "/OUT_PO6_BASE", "J6"), "PO3 Base 1": ("U1201", "/OUT_PO3_1", "J7"),
    "PO3 Base 2": ("U1301", "/OUT_PO3_2", "J8"), "Dew 1": ("U1401", "/OUT_DEW1", "J9"), "Dew 2": ("U1501", "/OUT_DEW2", "J10"),
}
J14_12V = [f"J14.{i}" for i in range(1, 9)]
J14_GND = [f"J14.{i}" for i in (9, 10, 12, 14, 17, 20, 23, 26, 29, 32, 35, 38)]
SPINE = ["/VIN_RAW", "Net-(Q201-D)", "/+12V_TAP", "Net-(Q202-D)", "+12V_IN"]
NETS = SPINE + [c[1] for c in CH.values()] + ["GND"]


def spread(pads, amps):
    return {p: amps / len(pads) for p in pads}


def shunt_share(bd):
    """R201's share of the shunt current with R217 in parallel: the copper of +12V_TAP and Net-(Q202-D) as a 2x2
    transfer impedance (1 A out of one shunt pad, drops read at both) in series with each 5 mΩ, same drop across both
    branches. None when the board has one shunt."""
    if "R217.1" not in bd.meta["pads"]:
        return None
    z = np.zeros((2, 2))
    for net, ref, pads, sign in (("/+12V_TAP", S5("Q204"), ("R201.1", "R217.1"), 1.0),
                                 ("Net-(Q202-D)", ["Q202.4"], ("R201.2", "R217.2"), -1.0)):
        for j, pj in enumerate(pads):
            r, _ = bd.net(net).solve(ref, {p: sign * (1.0 if p == pj else 1e-12) for p in pads})
            z[:, j] += [sign * r["drop_mV"][pk] * 1e-3 for pk in pads]
    m = z + np.diag([pb.ip.val("RSHUNT"), pb.ip.val("RSHUNT2")])
    a = np.block([[m, -np.ones((2, 1))], [np.ones((1, 2)), np.zeros((1, 1))]])
    return float(np.linalg.solve(a, np.array([0.0, 0.0, 1.0]))[0])


def specs(c, share=None):
    """{net: (ref pads, {load pad: amps})} for one case's currents; share: R201's part of the shunt current."""
    i_in, logic = c["in"], c["logic"]
    sw = i_in - logic  # the logic tap leaves +12V_TAP at R301, before the shunt
    s = {
        "/VIN_RAW": (["J1.2"], spread(S5("Q201"), i_in)),
        "Net-(Q201-D)": (["Q201.4"], {"Q204.4": i_in}),
        "/+12V_TAP": (S5("Q204"), {"R201.1": sw, "R301.1": logic}),
        "Net-(Q202-D)": (["R201.2"], {"Q202.4": sw}),
    }
    if share is not None:  # two shunts: each carries its share
        s["/+12V_TAP"] = (S5("Q204"), {"R201.1": sw * share, "R217.1": sw * (1 - share), "R301.1": logic})
        # R201.2 stays the reference and Q202.4 the spread load, as with one shunt; R217 feeds in its share
        s["Net-(Q202-D)"] = (["R201.2"], {"Q202.4": sw, "R217.2": -sw * (1 - share)})
    plus = {f"{u}.15": c[n] for n, (u, _, _) in CH.items()}
    plus.update({"U701.5": c["steppers"], "U1801.5": c["fan"], "U902.5": c["servo"], **spread(J14_12V, c["link"])})
    s["+12V_IN"] = (S5("Q202"), plus)
    for n, (u, net, j) in CH.items():
        if c[n] > 0:
            s[net] = ([f"{j}.1"], spread(OUT6(u), -c[n]))
    gnd = {f"{j}.2": -c[n] for n, (_, _, j) in CH.items()}
    gnd.update({"U1601.29": -c["steppers"] / 2, "U1701.29": -c["steppers"] / 2, "J16.1": -c["fan"], "J13.1": -c["servo"],
                "U302.2": -logic, **spread(J14_GND, -c["link"])})
    s["GND"] = (["J1.1"], gnd)
    return {net: (ref, {p: a for p, a in ld.items() if a != 0}) for net, (ref, ld) in s.items()}


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("--board", default=os.path.join(ROOT, "hw", "base_unit_hand", "base_unit_unlocked.kicad_pcb"))
    ap.add_argument("--out", default=os.path.join(ROOT, "hw", "base_unit_hand", "out"))
    ap.add_argument("--grid", type=float, default=0.15)
    a = ap.parse_args()
    os.makedirs(a.out, exist_ok=True)
    tmp = tempfile.mkdtemp(prefix="copper_")
    stem = os.path.splitext(a.board)[0]
    for ext in (".kicad_pcb", ".kicad_pro", ".kicad_dru"):
        if os.path.exists(stem + ext):
            shutil.copy(stem + ext, os.path.join(tmp, "b" + ext))
    pcb, npz = os.path.join(tmp, "b.kicad_pcb"), os.path.join(tmp, "cells.npz")
    subprocess.run([KICAD_CLI, "pcb", "drc", "--refill-zones", "--save-board", "--format", "json",
                    "-o", os.path.join(tmp, "drc.json"), pcb], check=True, capture_output=True)
    subprocess.run([KICAD_PYTHON, "-I", os.path.join(HERE, "extract.py"), pcb, npz, str(a.grid), ",".join(NETS)], check=True)
    bd = solve.Board(npz, pb.T_OZ * 1e6, pb.T_OZ_INNER * 1e6, pb.T_CU)
    try:
        board_rel = os.path.relpath(a.board, ROOT).replace(os.sep, "/")
    except ValueError:      # board on another drive (a scratch copy on C:): keep the absolute path
        board_rel = os.path.abspath(a.board).replace(os.sep, "/")
    res = {"board": board_rel,
           "board_sha256": hashlib.sha256(open(a.board, "rb").read()).hexdigest(),
           "grid_mm": a.grid, "outer_um": pb.T_OZ * 1e6, "inner_um": pb.T_OZ_INNER * 1e6, "t_cu": pb.T_CU, "cases": {}}
    share = shunt_share(bd)
    if share is not None:
        res["r201_share"] = round(share, 5)
        print(f"R201 carries {100 * share:.2f} % of the shunt current, R217 the rest")
    maps = {}
    for case, cur in pb.copper_currents().items():
        nets = {}
        for net, (ref, ld) in specs(cur, share).items():
            if not ld:
                continue
            r, J = bd.net(net).solve(ref, ld)
            nets[net] = {"loss_W": round(r["loss_W"], 6), "drop_mV": r["drop_mV"]}
            if case == "design":
                maps[net] = J
            print(f"{case:9s} {net:16s} {r['loss_W'] * 1e3:7.1f} mW")
        groups = {"spine": sum(nets[n]["loss_W"] for n in SPINE if n in nets),
                  "outputs": sum(nets[c[1]]["loss_W"] for c in CH.values() if c[1] in nets),
                  "return": nets["GND"]["loss_W"]}
        res["cases"][case] = {"currents": {k: round(v, 9) for k, v in cur.items()},
                              "groups": {k: round(v, 6) for k, v in groups.items()}, "nets": nets}
        print(f"{case:9s} spine {groups['spine'] * 1e3:.1f} mW, outputs {groups['outputs'] * 1e3:.1f} mW, "
              f"return {groups['return'] * 1e3:.1f} mW")
    with open(os.path.join(a.out, "copper.json"), "w", encoding="utf-8", newline="\n") as f:
        json.dump(res, f, indent=1)
        f.write("\n")
    import plot
    sup = np.max(np.stack([J for n, J in maps.items() if n != "GND"]), axis=0)
    cu_sup = np.isin(bd.lay, [NETS.index(n) + 1 for n in maps if n != "GND"])
    plot.draw(bd.meta, sup, cu_sup, "Supply at the 11.5 A latch (thermal design case): XT60 + → input path → +12V_IN → switches "
              "→ outputs", os.path.join(a.out, "copper_supply.png"))
    plot.draw(bd.meta, maps["GND"], bd.lay == NETS.index("GND") + 1,
              "Return at the 11.5 A latch: output GND pins → GND copper → XT60 −", os.path.join(a.out, "copper_return.png"))
    shutil.rmtree(tmp, ignore_errors=True)


if __name__ == "__main__":
    main()

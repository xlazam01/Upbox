"""Draw a floorplan board as an SVG: outline, keep-outs, fixed parts, block rects, courtyards, spine.

    python render.py <placed.kicad_pcb> <options.toml> <option> <out.svg>
"""
import sys, tomllib
import pcbnew

OX, OY = 37.5, 36.3
HOT = {"Input_Protection_1": "#d9480f", "Power_Output_1": "#e8590c", "Power_Output_2": "#e8590c",
       "Power_Output_3": "#e8590c", "Power_Output_4": "#e8590c", "Power_Output_5": "#e8590c",
       "Stepper_Channel_1": "#c2255c", "Stepper_Channel_2": "#c2255c", "Servo_Rail_1": "#f08c00",
       "Light_Output_1": "#f59f00", "Stepper_Supply_1": "#c2255c"}
COOL = ["#1971c2", "#0c8599", "#2f9e44", "#5f3dc4", "#1864ab", "#087f5b", "#364fc7", "#495057"]
S = 6  # px per mm
LABEL = {"Input_Protection_1": "INPUT", "Stepper_Channel_1": "ST1", "Stepper_Channel_2": "ST2",
         "Stepper_Supply_1": "ST sup", "Logic_Power_1": "LOGIC", "Ambient_Sensor_1": "AMB", "MCU_1": "MCU",
         "IO_Expander_1": "IO", "EEPROM_1": "EEP", "Fan_Output_1": "FAN", "Light_Output_1": "LIGHT",
         "Servo_Rail_1": "SERVO", "Dew_Probe_1": "DEW1", "Dew_Probe_2": "DEW2",
         **{f"Power_Output_{i}": f"PO{i}" for i in range(1, 6)}}


def to(v): return pcbnew.ToMM(v)


def cbox(fp):
    cy = fp.GetCourtyard(pcbnew.B_CrtYd if fp.IsFlipped() else pcbnew.F_CrtYd)
    b = cy.BBox() if cy.OutlineCount() else fp.GetBoundingBox(False)
    return [to(b.GetLeft()) - OX, to(b.GetTop()) - OY, to(b.GetRight()) - OX, to(b.GetBottom()) - OY]


def rect(b, fill, stroke, op=1.0, sw=0.6, dash=""):
    d = f' stroke-dasharray="{dash}"' if dash else ""
    return (f'<rect x="{b[0]*S:.1f}" y="{b[1]*S:.1f}" width="{(b[2]-b[0])*S:.1f}" height="{(b[3]-b[1])*S:.1f}" '
            f'fill="{fill}" fill-opacity="{op}" stroke="{stroke}" stroke-width="{sw}"{d}/>')


def text(x, y, s, size=11, color="#212529", weight="600", anchor="middle"):
    return (f'<text x="{x*S:.1f}" y="{y*S:.1f}" font-family="Segoe UI,Arial" font-size="{size}" '
            f'font-weight="{weight}" fill="{color}" text-anchor="{anchor}">{s}</text>')


def main():
    pcb, opts, name, out = sys.argv[1:5]
    spec = tomllib.load(open(opts, "rb"))[name]
    board = pcbnew.LoadBoard(pcb)
    W, L = 99.0, 118.0
    pad = 6
    el = [f'<svg xmlns="http://www.w3.org/2000/svg" width="{(W+2*pad)*S}mm" height="{(L+2*pad+14)*S}mm" '
          f'viewBox="{-pad*S} {-(pad+10)*S} {(W+2*pad)*S} {(L+2*pad+14)*S}">',
          f'<rect x="{-pad*S}" y="{-(pad+10)*S}" width="{(W+2*pad)*S}" height="{(L+2*pad+14)*S}" fill="#fff"/>',
          text(W / 2, -(pad + 4), f"Option {name}: {spec.get('short', '')}", 15),
          text(W / 2, -2.2, "BACK panel (y = 0)", 10, "#868e96", "400"),
          text(W / 2, L + 4.5, "FRONT panel (y = 118)", 10, "#868e96", "400"),
          rect([0, 0, W, L], "#f8f9fa", "#212529", 1, 1.5)]
    for k in ([0, 0, 2.5, L], [96.5, 0, W, L]):
        el.append(rect(k, "#adb5bd", "none", 0.35))
    colors, ci = {}, 0
    for blk, r in spec["blocks"].items():
        colors[blk] = HOT.get(blk) or COOL[ci % len(COOL)]
        ci += blk not in HOT
    for blk, r in spec["blocks"].items():
        for q in (r if isinstance(r[0], list) else [r]):
            el.append(rect(q, colors[blk], colors[blk], 0.10, 1.2, "6,3"))
    for fp in board.GetFootprints():
        b = cbox(fp)
        if b[0] > W: continue
        s = fp.GetSheetname()
        ref = fp.GetReference()
        blk = s or spec.get("extra", {}).get(ref)
        if blk:
            c = colors.get(blk, "#868e96")   # a block the option does not pack: grey, where it stands
            el.append(rect(b, c, c, 0.55, 0.4))
        else:
            el.append(rect(b, "#ced4da", "#495057", 0.9, 0.6))
            el.append(text((b[0] + b[2]) / 2, (b[1] + b[3]) / 2 + 0.7, ref, 9, "#343a40"))
    for name_, q in spec.get("reserve", {}).items():   # areas kept free for parts not in the schematic yet
        el.append(rect(q, "#ffffff", "#212529", 1.0, 1.2, "3,2"))
        el.append(text((q[0] + q[2]) / 2, (q[1] + q[3]) / 2 + 0.7, name_, 8, "#212529"))
    sp = spec.get("spine", [])
    for line in ([sp] if sp and not isinstance(sp[0][0], list) else sp):
        pts = " ".join(f"{x*S:.1f},{y*S:.1f}" for x, y in line)
        el.append(f'<polyline points="{pts}" fill="none" stroke="#c92a2a" stroke-width="7" stroke-opacity="0.35" '
                  f'stroke-linejoin="round" stroke-linecap="round"/>')
    for blk, r in spec["blocks"].items():
        q = r[0] if isinstance(r[0], list) else r
        lab = LABEL.get(blk, blk)
        el.append(text((q[0] + q[2]) / 2, (q[1] + q[3]) / 2 + 0.8, lab, 11, "#000", "700"))
    y = L + 9
    el.append(rect([2, y - 1.6, 5, y + 0.4], "#e8590c", "#e8590c", 0.55))
    el.append(text(6, y, "hot block", 10, anchor="start", weight="400"))
    el.append(rect([24, y - 1.6, 27, y + 0.4], "#1971c2", "#1971c2", 0.55))
    el.append(text(28, y, "cool block", 10, anchor="start", weight="400"))
    el.append(rect([46, y - 1.6, 49, y + 0.4], "#ced4da", "#495057", 0.9))
    el.append(text(50, y, "fixed part", 10, anchor="start", weight="400"))
    el.append(f'<line x1="{68*S}" y1="{(y-0.6)*S}" x2="{73*S}" y2="{(y-0.6)*S}" stroke="#c92a2a" stroke-width="7" stroke-opacity="0.35"/>')
    el.append(text(74, y, "12 V spine", 10, anchor="start", weight="400"))
    el.append("</svg>")
    open(out, "w", encoding="utf-8").write("\n".join(el))


main()

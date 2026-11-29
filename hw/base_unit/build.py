"""Base Unit root: every block sheet and every panel connector, joined by net labels.

Connectors and their parts follow docs/requirements/CONN-connector-list.md; the link pinout is fw/pinmap/board_pins.toml.
Labels on nets that only join sheet pins carry ERC exclusions written by schgen (KiCad reports them as not connected;
the netlist is right).
Regenerate: python hw/base_unit/build.py"""
import json
import pathlib
import sys

HERE = pathlib.Path(__file__).resolve().parent
HW = HERE.parent
sys.path[:0] = [str(HW / "tools" / "schgen"), str(HW / "blocks")]

import ambient_sensor  # noqa: E402
import internal_sensor  # noqa: E402
import dew_probe  # noqa: E402
import eeprom  # noqa: E402
import fan_output  # noqa: E402
import input_protection  # noqa: E402
import io_expander  # noqa: E402
import light_output  # noqa: E402
import logic_power  # noqa: E402
import mcu  # noqa: E402
import power_output  # noqa: E402
import servo_rail  # noqa: E402
import stepper_channel  # noqa: E402
import stepper_supply  # noqa: E402
from schgen import Page, Project  # noqa: E402

LINK = json.loads((HW / "pins" / "mcu_pins.json").read_text(encoding="utf-8"))["link"]
POWER = {"GND", "+3V3", "+12V_IN"}
LINK_NET = {"+12V_EXT": "+12V_IN"}   # the link's 12 V block is the protected rail (#40, no link fuse)

NOTE = """UpBox Base Unit
Purpose: root of the Base Unit: every block sheet and every panel connector (CONN-connector-list.md), joined by net labels; the board-to-board link socket per fw/pinmap/board_pins.toml.
Requirements: CONN-01, CONN-02, CONN-03, SCH-HIE-03, SCH-HIE-04
Status: REVIEW
Interface: none (root)
Key refs: docs/requirements/CONN-connector-list.md; hw/pins/mcu_pins.json; fw/pinmap/board_pins.toml [expander.base]
Pinouts (approved on PR #76, see CONN-connector-list.md): XT60 1 -, 2 + (as the footprint silk and the + moulded on the part); Power Output Micro-Fit 1 out, 2 GND; Stepper Micro-Fit 1 GND, 2 B2, 3 A2, 4 HOME, 5 B1, 6 A1 (#198: the pinout of the earlier UpBox boards, so motor cables carry over); RCA centre out, shell GND; Flat Panel per ADR 0013 (1 GND, 2 +12 V, 3 LED−, 4 servo bus); Fan Output JST PH 1 GND, 2 +12 V, 3 tach, 4 PWM (#83).
Ambient Sensor J3: Same Sky SJ1-42534-SMT-TR, pinout from Same Sky's pin table (#194; closes the PJ-242 check, #19).
SWD (#103): J15 JST PH 1x3 2.0 mm, footprint only (DNP, no fee), header hand-fitted when needed: 1 GND, 2 SWCLK, 3 SWDIO (MartinLaza's probe cable). No VTref and no NRST: probes that sense VTref (genuine ST-LINK) need it from +3V3 by a flying lead. SWCLK is PA14-BOOT0, held low by RBOOT 10k. No DFU button (#102): the first firmware goes on over SWD, later updates start from the host's update command, which makes the firmware enter the ROM bootloader (MC-06)."""


def build():
    p = Page("UpBox Base Unit", "root", paper="A1")
    p.note(NOTE, (12, 10), (420, 20))
    pwr, flg = iter(range(1, 999)), iter(range(1, 99))

    def power(net, at, out_dir):
        """A power symbol at the end of a stub, turned to point away along the stub (dx, dy)."""
        if net == "GND":
            rot = {(-1, 0): 270, (1, 0): 90, (0, 1): 0, (0, -1): 180}[out_dir]
            lib = "GND"
        else:
            rot = {(-1, 0): 90, (1, 0): 270, (0, -1): 0, (0, 1): 180}[out_dir]
            lib = "+12V" if net == "+12V_IN" else net
        p.part(f"power:{lib}", f"#PWR{next(pwr)}", net, at, rot, txt="lib")

    def flag(at, rot=0):
        p.part("power:PWR_FLAG", f"#FLG{next(flg)}", "PWR_FLAG", at, rot, txt="hide")

    def stub(a, d, net, length=6, side=1):
        """A stub from a pin out along d, ending in a label, a power symbol or a no-connect (net None). A top or bottom
        pin gets a short leg, then turns towards `side` (away from the symbol's centre) so the label reads level."""
        if net is None:
            p.nc(a)
            return
        if d[1]:                                                  # top/bottom pin: short leg, then away from centre
            leg = (a[0], a[1] + 3 * d[1])
            if net in POWER:
                p.wire(a, leg)
                power(net, leg, (0, d[1]))
                return
            end = (leg[0] + side * length, leg[1])
            p.wire(a, leg, end)
            p.label(net, end, 180 if side < 0 else 0)
            return
        end = (a[0] + length * d[0], a[1])
        p.wire(a, end)
        if net in POWER:
            power(net, end, d)
        else:
            p.label(net, end, 180 if d[0] < 0 else 0)

    def sheet(name, child, at, nets=None, width=34, **fields):
        """A sheet symbol sized to its pins; each pin to its root net (default: the label's own name)."""
        nets = nets or {}
        labels = child.hlabels_by_name()
        left = [n for n, s in labels if s == "input"]
        right = [n for n, s in labels if s != "input"]
        rows = max(len(left), len(right))
        pins = [(n, 2 + 2 * i) for i, n in enumerate(left)] + [(n, 2 + 2 * i) for i, n in enumerate(right)]
        s = p.sheet(name, child, at, (width, 2 * rows + 2), pins, **fields)
        for n in left:
            stub(s.pin(n), (-1, 0), nets.get(n, n))
        for n in right:
            stub(s.pin(n), (1, 0), nets.get(n, n))
        return s

    def connector(lib, ref, value, code, at, fp, nets, mirror=None):
        """A connector with every pin stubbed outward to nets[pin number]; stacked pins are wired once. Adjacent pins
        on one side that carry the same positive rail share a short bus with one power symbol at its top."""
        j = p.part(lib, ref, value, at, 0, fp, mirror=mirror, txt="hide", **mcu.lcsc(code))
        pins = {}
        for num, _, _ in j.symbol.pins(1):
            pins.setdefault(j.pin(num), num)
        side_runs = {}
        for a, num in pins.items():
            d, net = j.pin_out(num), nets.get(num)
            if net in POWER - {"GND"} and d[1] == 0:           # GND keeps one turned symbol per pin
                side_runs.setdefault((d, a[0]), []).append((a[1], net))
        bussed = set()
        for (d, x), rows in side_runs.items():
            rows.sort()
            run = [rows[0]]
            for r in rows[1:] + [(None, None)]:
                if r[0] is not None and r[0] - run[-1][0] == 2 and r[1] == run[0][1] and (x, r[0] - 1) not in pins:
                    run.append(r)
                    continue
                if len(run) > 1:                                  # bus the run: stubs to x_out, one symbol at the end
                    xo, net = x + 4 * d[0], run[0][1]
                    ys = [y for y, _ in run]
                    for y in ys:
                        p.wire((x, y), (xo, y))
                        bussed.add((x, y))
                    p.wire((xo, ys[0]), *[(xo, y) for y in ys[1:]])
                    for y in ys[1:-1]:
                        p.junction((xo, y))
                    end = (xo, ys[0] - 2) if net != "GND" else (xo, ys[-1] + 2)
                    p.wire((xo, ys[0] if net != "GND" else ys[-1]), end)
                    p.junction((xo, ys[0] if net != "GND" else ys[-1]))
                    power(net, end, (0, -1) if net != "GND" else (0, 1))
                run = [r]
        for a, num in pins.items():
            if a not in bussed:
                stub(a, j.pin_out(num), nets.get(num), side=-1 if a[0] < at[0] else 1)
        top = min(y for _, y in pins)                              # name and value above the pins
        j.place_text("Reference", (at[0] + 1, top - 5), "left")
        j.place_text("Value", (at[0] + 1, top - 3), "left")
        return j

    # ---------------------------------------------------------------- sheets
    ip = sheet("Input_Protection_1", input_protection.build(), (40, 50))
    lp = sheet("Logic_Power_1", logic_power.build(), (40, 80))
    amb = sheet("Ambient_Sensor_1", ambient_sensor.build(), (40, 115))
    dew = dew_probe.build()
    for c, y in ((1, 145), (2, 160)):
        sheet(f"Dew_Probe_{c}", dew, (40, y), {"ADC": f"DEW_PROBE{c}", "PROBE": f"PROBE{c}"}, Channel=str(c))
    sheet("Stepper_Supply_1", stepper_supply.build("Base"), (40, 180),
          {"EN": "STEP_EFUSE_EN", "FLT": "STEP_EFUSE_FLT"})

    sheet("MCU_1", mcu.build(), (140, 50))                       # SWD J15 (#103)
    sheet("Servo_Rail_1", servo_rail.build(), (140, 140),
          {"SERVO_EN": "SERVO_EFUSE_EN", "SERVO_FLT": "SERVO_EFUSE_FLT",
           "SERVO_TX": "SERVO_OUT", "SERVO_VP": "FP_12V", "SERVO_SIG": "FP_SERVO_SIG"})
    sheet("Light_Output_1", light_output.build(), (140, 162), {"LIGHT_K": "FP_LED_K"})

    po = power_output.build()
    for i, (ch, bias) in enumerate((("PO6_BASE", "+3V3"), ("PO3_1", "GND"), ("PO3_2", "GND"), ("DEW1", "GND"),
                                    ("DEW2", "GND"))):
        sheet(f"Power_Output_{i + 1}", po, (240, 50 + 20 * i),
              {"IN": f"IN_{ch}", "SENSE": f"IS_{ch}", "DEN": "DEN_BASE", "IN_BIAS": bias, "OUT": f"OUT_{ch}"},
              Channel=ch)
    st = stepper_channel.build()
    for c, (ms1, y) in enumerate((("GND", 160), ("+3V3", 190)), 1):  # UART addresses 0 and 1
        sheet(f"Stepper_Channel_{c}", st, (240, y),
              {"STEP": f"STEP{c}", "DIR": f"DIR{c}", "ENN": "ENN_BASE", "MS1": ms1, "MS2": "GND",
               "HOME_CONN": f"HOME_CONN{c}", "DIAG": f"DIAG{c}", "HOME": f"HOME{c}",
               **{o: f"STEPPER{c}_{o}" for o in ("OA1", "OA2", "OB1", "OB2")}}, Channel=f"Focuser {c}")
    sheet("Fan_Output_1", fan_output.build(), (40, 205), {"FAN_EN": "FAN_EFUSE_EN", "FAN_FLT": "FAN_EFUSE_FLT"})
    sheet("IO_Expander_1", io_expander.build(), (140, 180))      # last, so the pages above keep their numbers
    sheet("EEPROM_1", eeprom.build(), (140, 210))
    sheet("Internal_Sensor_1", internal_sensor.build(), (140, 225))   # #188, last: earlier pages keep their numbers

    # ---------------------------------------------------------------- connectors (back and front panel, link)
    x = 380
    j1 = connector("Connector_Generic:Conn_01x02", "J1", "XT60PW-M 12V IN", "C98732", (x, 50),
                   "Connector_AMASS:AMASS_XT60PW-M_1x02_P7.20mm_Horizontal", {"1": "GND", "2": "VIN_RAW"})
    for n, dy in (("2", 2), ("1", -2)):                          # the input and GND are driven from here
        a = j1.pin(n)
        p.wire((a[0] - 3, a[1]), (a[0] - 3, a[1] + dy))
        p.junction((a[0] - 3, a[1]))
        flag((a[0] - 3, a[1] + dy), 0 if dy < 0 else 180)
    usb = {**{n: "VBUS_CONN" for n in ("A4", "A9", "B4", "B9")}, "A5": "CC1", "B5": "CC2",
           "A6": "DP_CONN", "B6": "DP_CONN", "A7": "DM_CONN", "B7": "DM_CONN",
           **{n: "GND" for n in ("A1", "A12", "B1", "B12")}, "SH": "SHIELD"}
    connector("Connector:USB_C_Receptacle_USB2.0_16P", "J2", "USB-C", "C165948", (x + 20, 80),
              "Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12", usb)
    connector("Connector_Audio:AudioJack4", "J3", "Ambient Sensor", "C4992566", (x, 130),     # SJ1-42534 (#194)
              "UpBox:Jack_2.5mm_SameSky_SJ1-4253x_Horizontal",
              {"T": "AMB_VDD", "R1": "AMB_SDA", "R2": "AMB_SCL", "S": "GND"})
    for c, y in ((1, 150), (2, 165)):
        connector("Connector_Audio:AudioJack3", f"J{3 + c}", f"Dew Probe {c}", "C4992325", (x, y),
                  "UpBox:Jack_3.5mm_SameSky_SJ1-351x_Horizontal", {"T": f"PROBE{c}", "R": "GND", "S": "GND"})
    p.note("Dew Probes J4, J5 (#194): mono or stereo 3.5 mm jack, mono preferred. Fitted: Same Sky MJ1-3510-SMT-TR "
           "(mono, C4992325). The footprint is the stereo SJ1-351x-SMT land pattern, so the stereo SJ1-3515-SMT-TR "
           "(C22359767) fits too: its ring R goes to GND (#38), its switch pads have no net. Probe cable: TS or TRS "
           "plug.", (x + 22, 147), (70, 8))
    for i, (ch, name) in enumerate((("PO6_BASE", "Host 5A"), ("PO3_1", "3A Output 1"), ("PO3_2", "3A Output 2"))):
        connector("Connector_Generic:Conn_01x02", f"J{6 + i}", name, "C122431", (x, 185 + 10 * i),
                  "Connector_Molex:Molex_Micro-Fit_3.0_43045-0200_2x01_P3.00mm_Horizontal",
                  {"1": f"OUT_{ch}", "2": "GND"})
    for i, ch in enumerate(("DEW1", "DEW2")):
        connector("Connector:Conn_Coaxial", f"J{9 + i}", f"Dew Channel {i + 1}", "C4992759", (x, 220 + 14 * i),
                  "UpBox:RCA_SameSky_RCJ-04_Horizontal", {"1": f"OUT_{ch}", "2": "GND"})
        mf = connector("Connector_Generic:Conn_01x02", f"J{17 + i}", f"Dew Channel {i + 1} Micro-Fit (DNP)",
                       "C122431", (x + 30, 220 + 14 * i),
                       "Connector_Molex:Molex_Micro-Fit_3.0_43045-0200_2x01_P3.00mm_Horizontal",
                       {"1": f"OUT_{ch}", "2": "GND"})
        mf.dnp = True                                          # footprint only: fitted instead of the RCA (#188)
    p.note("Dew Channels (#188): RCA J9/J10 (Same Sky RCJ-04x) or Micro-Fit 2x1 J17/J18, one per channel. The "
           "footprints overlap, so only one is ever fitted. Default: RCA fitted, Micro-Fit DNP. For Micro-Fit, swap "
           "the two in the assembly BOM.", (x + 60, 217), (60, 8))
    for c in (1, 2):
        connector("Connector_Generic:Conn_02x03_Top_Bottom", f"J{10 + c}", f"Stepper {c}", "C127367",
                  (x, 240 + 15 * c), "Connector_Molex:Molex_Micro-Fit_3.0_43045-0600_2x03_P3.00mm_Horizontal",
                  {"1": "GND", "2": f"STEPPER{c}_OB2", "3": f"STEPPER{c}_OA2", "4": f"HOME_CONN{c}",
                   "5": f"STEPPER{c}_OB1", "6": f"STEPPER{c}_OA1"})
    connector("Connector_Generic:Conn_02x02_Top_Bottom", "J13", "Flat Panel", "C122413", (x, 290),
              "Connector_Molex:Molex_Micro-Fit_3.0_43045-0400_2x02_P3.00mm_Horizontal",
              {"1": "GND", "2": "FP_12V", "3": "FP_LED_K", "4": "FP_SERVO_SIG"})        # ADR 0013
    connector("Connector_Generic:Conn_01x04", "J16", "Fan", "C131334", (x, 305),           # inside, near the front plate
              "Connector_JST:JST_PH_B4B-PH-K_1x04_P2.00mm_Vertical",
              {"1": "GND", "2": "FAN_VP", "3": "FAN_TACH_CONN", "4": "FAN_PWM_CONN"})   # PC fan pinout (#83)
    connector("Connector_Generic:Conn_02x20_Odd_Even", "J14", "Board link", "C25503128", (500, 90),
              "Connector_PinSocket_2.54mm:PinSocket_2x20_P2.54mm_Vertical",
              {str(e["pin"]): LINK_NET.get(e["net"], e["net"]) for e in LINK})
    swd = connector("Connector_Generic:Conn_01x03", "J15", "SWD (DNP)", "C131339", (500, 150),
                    "Connector_JST:JST_PH_B3B-PH-K_1x03_P2.00mm_Vertical",
                    {"1": "GND", "2": "SWCLK", "3": "SWDIO"})
    swd.dnp = True                                             # footprint only (#77, #103): no setup fee
    return p


def project():
    return Project("base_unit", build())


if __name__ == "__main__":
    for f in HERE.glob("*.kicad_sch"):   # the board and KiCad's board setup in the project file are kept
        f.unlink()
    project().write(HERE)
    # the hand-routed board (hw/base_unit_hand) gets the same schematic, so it opens as one project
    sys.path.insert(0, str(HW / "tools" / "tidy"))
    import hand_schematic  # noqa: E402
    hand_schematic.sync()

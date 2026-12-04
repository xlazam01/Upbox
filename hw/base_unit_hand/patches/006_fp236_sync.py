"""#236 (ADR 0013): bring the hand-routed board in line with the new Flat Panel schematics (run with KiCad's python).

  python fp236_sync.py BOARD

1. Renames the nets whose copper stays: FP_SERVO_V -> FP_12V, FP_LIGHT -> FP_LED_K, LIGHT_CC_EN -> LIGHT_EN,
   SERVO_VSENSE -> LIGHT_VSENSE, and the buck output Net-(U902-IN) -> +12V_IN (kept only at the eFuse IN).
2. pcbgen.sync(): parts added, removed or swapped by schematic path, every pad gets its netlist net.
3. Copper of nets that no pad carries any more is deleted, and so is the old buck rail pour.
4. Reused spots: the new parts that take an old part's place and topology land on its pads (RSET1/RSET2/CSET on
   the old IADJ divider, REN on the old LM3409 EN pull-down, the pin 3 divider on the old Servo V+ divider), so the
   traces from the MCU and the expander still end on a pad.
"""
import os
import sys

HERE = os.path.dirname(os.path.abspath(__file__))
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools", "pcbgen"))   # moved from hw/tools/tidy (#262)
sys.path.insert(0, os.path.join(HERE, "..", "..", "tools", "tidy"))
import pcbnew  # noqa: E402
import pcbgen  # noqa: E402

RENAME = {"/FP_SERVO_V": "/FP_12V", "/FP_LIGHT": "/FP_LED_K", "/LIGHT_CC_EN": "/LIGHT_EN",
          "/SERVO_VSENSE": "/LIGHT_VSENSE", "Net-(U902-IN)": "+12V_IN"}
KEEP_IN = (123.0, 116.5, 127.5, 125.5)  # the eFuse IN pour and its vias; the rest of the old buck rail goes
DROP_ZONES = ("Net-(U902-IN) rail Servo_Rail_1", "Net-(U902-IN) island Servo_Rail_1")
# new ref <- old ref whose place it takes (same footprint, same pin roles)
REUSE = {"R1019": "R1010", "R1020": "R1011", "C1011": "C1008", "R1023": "R1012",
         "R1021": "R913", "R1022": "R917", "C1012": "C909"}


def mm(v):
    return pcbnew.ToMM(v)


def inside(item, box):
    bb = item.GetBoundingBox()
    x1, y1, x2, y2 = box
    return x1 <= mm(bb.GetLeft()) and mm(bb.GetRight()) <= x2 and y1 <= mm(bb.GetTop()) and mm(bb.GetBottom()) <= y2


def main(path):
    board = pcbnew.LoadBoard(path)
    old_pos = {fp.GetReference(): (fp.GetPosition(), fp.GetOrientation(), fp.IsFlipped())
               for fp in board.GetFootprints()}

    # 1. renames: move every copper item of the old net onto the new one
    for old, new in RENAME.items():
        src = board.FindNet(old)
        if src is None:  # already renamed by an earlier run
            print(f"  {old}: not on the board, skipped")
            continue
        dst = pcbgen.board_net(board, new, {})
        moved = 0
        for t in list(board.GetTracks()):
            if t.GetNetCode() == src.GetNetCode():
                if old == "Net-(U902-IN)" and not inside(t, KEEP_IN):
                    board.Delete(t)
                    continue
                t.SetNet(dst)
                moved += 1
        for z in list(board.Zones()):
            if z.GetNetCode() == src.GetNetCode():
                if z.GetZoneName() in DROP_ZONES:
                    board.Delete(z)
                    continue
                z.SetNet(dst)
                moved += 1
        print(f"  {old} -> {new}: {moved} copper items")

    # 2. sync with the netlist
    hw = os.path.join(HERE, "..", "..")
    comps, nets = pcbgen.read_netlist(os.path.join(hw, "base_unit", "base_unit.kicad_sch"))
    fps, new = pcbgen.sync(board, comps, nets, os.path.join(hw, "base_unit"))
    print(f"  new parts: {', '.join(new)}")

    # 4. reused spots
    for ref, src in REUSE.items():
        if src not in old_pos:  # placed by an earlier run
            continue
        pos, rot, flipped = old_pos[src]
        fp = fps[ref]
        if flipped != fp.IsFlipped():
            fp.Flip(fp.GetPosition(), pcbnew.FLIP_DIRECTION_LEFT_RIGHT)
        fp.SetOrientation(rot)
        fp.SetPosition(pos)
        print(f"  {ref} at {src}'s place ({mm(pos.x):.2f}, {mm(pos.y):.2f})")

    # 3. copper of nets no pad carries any more
    live = {p.GetNetCode() for fp in board.GetFootprints() for p in fp.Pads() if p.GetNetCode() > 0}
    dead_t = [t for t in board.GetTracks() if t.GetNetCode() > 0 and t.GetNetCode() not in live]
    dead_z = [z for z in board.Zones() if z.GetNetCode() > 0 and z.GetNetCode() not in live]
    for it in dead_t + dead_z:
        board.Delete(it)
    print(f"  deleted {len(dead_t)} tracks/vias and {len(dead_z)} zones of dead nets")
    board.Save(path)


if __name__ == "__main__":
    main(sys.argv[1])

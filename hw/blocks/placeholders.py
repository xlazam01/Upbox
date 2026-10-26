"""Placeholder sheets for blocks whose contracts are still in review: interface only (hierarchical labels, no circuit),
so the Base Unit root can wire them now. Each is replaced by its real block module once its contract merges; the
interface here follows the pin map (hw/pins/mcu_pins.json, fw/pinmap/board_pins.toml) and the connector list."""
from schgen import Page

# name, contract, (inputs, outputs, bidirectional)
FLAT_PANEL = ("Flat Panel", "flat_panel", "the Flat Panel contract, PR #63", (
    ["LIGHT_PWM", "LIGHT_SET", "SERVO_OUT", "SERVO_EFUSE_EN", "LIGHT_EFUSE_EN", "SERVO_VSEL0", "SERVO_VSEL1",
     "LIGHT_CC_EN"],
    ["SERVO_EFUSE_FLT", "LIGHT_EFUSE_FLT", "FP_SERVO_V", "FP_LIGHT", "FP_SERVO_SIG"],
    ["I2C_INT_SDA", "I2C_INT_SCL"]))
STORAGE_IO = ("Storage and I/O", "storage_io", "the storage and I/O contract, PR #64", (
    ["STEP_EFUSE_FLT", "SERVO_EFUSE_FLT", "LIGHT_EFUSE_FLT", "FAN_EFUSE_FLT"],
    ["EXP_INT", "STEP_EFUSE_EN", "SERVO_EFUSE_EN", "LIGHT_EFUSE_EN", "SERVO_VSEL0", "SERVO_VSEL1", "LIGHT_CC_EN",
     "AMB_PWR_EN_N", "FAN_EFUSE_EN"],
    ["I2C_INT_SDA", "I2C_INT_SCL", "NRST"]))


def build(block):
    title, stem, contract, (ins, outs, bidir) = block
    p = Page(f"{title} (placeholder)", stem)
    p.placeholder = True
    p.note(f"""{title} (placeholder)
Purpose: interface only, so the Base Unit root can be wired while {contract} is in review; no circuit yet. Replaced by the generated block once the contract merges.
Requirements: SCH-HIE-03 (docs/requirements/REQ-SCH-schematic-rules.md)
Status: DRAFT
Interface: {", ".join(ins)} (in); {", ".join(outs)} (out); {", ".join(bidir)} (bidir)
Key refs: hw/pins/mcu_pins.json, fw/pinmap/board_pins.toml, docs/requirements/CONN-connector-list.md
Open: every label here dangles on purpose; the project's ERC exclusions cover them (schgen Page.placeholder).""",
           (12, 10), (200, 16))
    for i, n in enumerate(ins):
        p.hlabel(n, (60, 50 + 2 * i), "input", 180)
    for i, n in enumerate(outs + bidir):
        p.hlabel(n, (140, 50 + 2 * i), "output" if n in outs else "bidirectional", 0)
    return p

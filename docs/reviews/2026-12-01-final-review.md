# Base Unit: final review before BOM prep and manufacturing (2026-12-01)

Snapshot: `main` at f5c3c5d (after PRs #244–#251). Schematic: `hw/base_unit_hand/*.kicad_sch`, the copy made by
`hand_schematic.py`. It is netlist-identical to `hw/base_unit/*.kicad_sch`: 328 parts, 0 differences in value or
pin connectivity. Board: `hw/base_unit_hand/base_unit_unlocked.kicad_pcb`. Nothing in the snapshot was changed.

KiCad DRC items are left out on purpose: MartinLaza went through every one and accepted them.

This review builds on `2026-11-29-final-review.md` and `2026-11-29-package-audit.md`. Findings settled there are not
repeated.

**Method.**
- Mechanical checks:
  - calc tests;
  - ERC on the hand schematic;
  - every MCU pin's net in the hand schematic netlist against `UpBox.ioc` and `hw/pins/mcu_pins.json`;
  - a KiCad-Python audit of the board against the JLC fab and assembly limits in
    `.claude/skills/pcb-layout/references/parameters.md`;
  - `partscheck.py` on the hand netlist.
- Two independent schematic reviews: `hw-reviewer-strict` (worst case, datasheets) and `hw-reviewer-diy` (BOM, JLC
  class, live stock). The DIY review queried the JLCPCB parts endpoint on 2026-12-01 for the 91 BOM codes and their
  45 alternatives.
- Every finding below was re-checked by hand against the netlist, `hw/calc`, the datasheet or the saved stock data.
  Agent findings that were dropped or changed are listed in section 6.

**Severity.**
- **blocker**: the order cannot be placed as the files stand, or the assembled board does not work as ordered.
- **should-fix**: a real risk or a wrong contract. Decide before ordering, or before the firmware that depends on it
  is written.
- **note**: worth knowing at BOM prep or bring-up. No change needed.

## Status (decisions by MartinLaza, 2026-12-01)

| # | Decision | Where |
|---|---|---|
| B1 | Fit TPS259470A; firmware latches through EN on FLT | PR #254 |
| B2 | MartinLaza sources MJ1-3510 outside JLC (J4/J5 stay as drawn; consign to JLC or fit by hand) | no change |
| S1 | Firmware/contract fix: PB8 push-pull only while sending (confirmed by servo-s1) | PR #255 |
| S2 | Accepted: drive checked against the WeAct reference (2 × 10 pF, no REXT); MC-04 on a per-pin stray | PR #256 |
| S3 | Accepted deviation: 56 mA peak, at most 9 µs per low run | PR #255 |
| S4 | Accepted: JLC adds edge rails, panel fiducials and tooling holes itself | no change |
| S5 | Documents updated; the `UpBox.ioc` CubeMX re-save is still a GUI step | PR #257 |

## Summary

| # | Severity | Finding |
|---|---|---|
| B1 | blocker | TPS259470**L** (U701, U902, U1801): 1 piece in JLC stock, 15 needed |
| B2 | blocker | MJ1-3510 Dew Probe jacks (J4, J5): 0 in JLC stock, 10 needed |
| S1 | should-fix | Servo bus driver latches the line low if PB8 runs open-drain, which FP-14 prescribes |
| S2 | should-fix | Crystal drive level: REXT cannot trim it without killing the start-up margin; the drive check left `checks()` |
| S3 | should-fix | Buffer sinks 56 mA in the pin-2-on-pin-4 fault, over its 50 mA absolute max; the calc averages an absolute max |
| S4 | should-fix | Board has connectors 1–1.5 mm over the edge and no fiducials: order with edge rails |
| S5 | should-fix | Firmware-facing documents still on the pre-R3 pin map (pin map README, REQ-MCU MC-16 / open point 7, REQ-SN) |
| N1–N14 | note | See section 4 |

The circuit changes applied after the 2026-11-29 review are correct in the netlist, the calcs and the board
(section 5).

## 1. Blockers

### B1 blocker: TPS259470L is not in JLC stock

- **Fact:** C3662793 TPS259470LRPWR has **1** piece in JLC stock (live query 2026-12-01). It is listed at
  $11.39 at the 10-piece tier, against about $1.15 in earlier reviews. Three per box gives **15 for a batch of 5**.
  The board uses it on U701 (stepper eFuse), U902 (Servo Rail / Flat Panel) and U1801 (fan).
- **Evidence:** `hw/parts.toml:793` (`[parts.C3662793]`, latch-off). The alternative C3662799 TPS259470ARPWR has
  9091 in stock at $1.20 (`hw/parts.toml:1134`, "auto-retry; firmware latches through EN, #34").
- **Proposed fix (MartinLaza decides):**
  - **(a)** Buy 15–20 of the L from TI, Mouser or LCSC and have JLC place them as consigned parts. Keeps the
    latch-off behaviour that FP-03 and the fan block assume. The consignment fee and lead time are not checked.
  - **(b) Recommended.** Fit the A on all three. Same footprint and pinout. Firmware latches through EN on FLT: the
    fallback already recorded in `parts.toml:1134` and the 2026-10-28 triage. Costs +$0.15/box against the old L
    price.
  - If (b): REQ text that says "latch-off" (FP-03, the fan and stepper eFuse lines) needs a firmware-latch note, and
    the auto-retry cycle into a hard short has to fit the copper and thermal checks that were done at the trip
    current. Re-run the eFuse calc with the A's retry duty.

### B2 blocker: Dew Probe jacks J4, J5 are out of stock

- **Fact:** C4992325 MJ1-3510-SMT-TR has **0** in JLC stock; 10 are needed.
- **Evidence:** live query 2026-12-01. `hw/parts.toml:1566`, with alternative C22359767 SJ1-3515-SMT-TR
  (`hw/parts.toml:1576`): 340 in stock, $1.60 at 10, same land pattern, ring tied to GND.
- **Proposed fix:** fit SJ1-3515 on J4/J5 (+$1.66/box), a BOM-only swap. Check the Dew Probe plug against a stereo
  jack: a mono 3.5 mm plug shorts the ring contact to the sleeve, which is GND anyway. Same Sky's contact mapping is
  still the open hand check from the last review (5.2).
- **Related:** J3 SJ1-42534 has 23 in stock against 5 needed. That is fine for this batch, but its alternative
  C4991678 has 0, so there is no second source.

## 2. Should-fix

### S1 should-fix: servo bus TX latches low with PB8 in open-drain mode

- **Fact:** the `/SERVO_OUT` net is U801.62 (PB8), U903.2 (A) and R917.1, nothing else. The path is:
  1. U903's Y output drives node N (Q901 source) through R914 47 Ω.
  2. R917 2.2 kΩ feeds N back to A.
- **What goes wrong:**
  1. PB8 sends a 0. Y goes low, so N goes low (about 50 mV against R915 4.7 kΩ).
  2. PB8 releases for a 1. A's only pull-up is now R917 to N, which is low. With PB8's internal 25–55 kΩ pull-up,
     A sits at about 0.2 V, under VIL 0.8 V.
  3. Y stays low. The rest of the packet goes out as one long low until `SERVO_DE` drops.
- **Effect:** with the circuit as the contract describes it (`REQ-FP-flat-panel.md:65` FP-14 and `:72`, "PB8 as
  USART3 half-duplex in open-drain mode"; `hw/blocks/servo_rail.py:140`), the servo never sees a valid byte. FP-12
  (`hw/calc/flat_panel.py`) does not model the transmit loop. The 2026-11-29 review (1.6) said push-pull, but the
  contract was written as open-drain.
- **Evidence:** netlist (`kicad-cli sch export netlist`); SN74LVC1G126 datasheet p5 §5.3 (VIL 0.8 V at
  VCC 3–3.6 V); DS13560 p94 Table 55 (RPU 25–55 kΩ).
- **Proposed fix (no copper):**
  - **FP-14:** PB8 in AF **push-pull** from raising `SERVO_DE` until transmit complete. In the transmit-complete
    interrupt: drop `SERVO_DE`, then set PB8 back to open-drain or input before the servo answers. A push-pull high
    on PB8 would override R917 and hide the servo's reply.
  - **FP-12:** add a check "A ≥ VIH while PB8 sends a 1 with Y low". It fails for open-drain and passes for
    push-pull.
  - **Unverified:** how the G0 USART drives a push-pull TX pin in half-duplex mode (RM0444 is not in
    `hw/datasheets`).
  - **Order decision:** this is the bench test the 2026-11-29 review asked for before ordering, and it is still not
    done: 1 Mbit/s against a real STS3215 on 1 m of cable. If the push-pull/release sequence cannot be made to work,
    the hardware fix is to take R917 to a separate receive pin (for example the USART3 RX alternate). That is a PCB
    change.

### S2 should-fix: crystal drive level cannot be trimmed with REXT (MC-04)

- **Fact:** `hw/calc/mcu.py` `drive_level()` gives **130 µW** at full-rail swing for Y801 (YXC X32258MOB4SI,
  DL 100 µW, R1 ≤ 150 Ω, C0 ≤ 3 pF, CL 12 pF; datasheet p3). `rext_needed()` says **1.63 kΩ** to reach 80 µW.
- **The problem:** REXT adds to the loss the oscillator has to overcome. With gm_crit = 4·(ESR + REXT)·ω²·(C0 + CL)²:

  | REXT | gm_crit / Gm max (1.5 mA/V, DS13560 p83 Table 42) | Drive bound |
  |---|---|---|
  | 0 Ω | 0.227 | 130 µW |
  | 180 Ω | 0.50 (the MC-04 limit) | 129 µW |
  | 510 Ω | 1.00 | 123 µW |
  | 1.63 kΩ | 2.7: does not start | 81 µW |

  So the REQ-MCU sentence "REXT SHALL allow the drive level to be trimmed" cannot be met.
- **Also:**
  - The drive line was taken out of `checks()` in PR #251. MC-04's 80 % limit now rests only on a bring-up TEST.
  - That TEST ("measure the OSC_OUT swing") changes what it measures. A 10 pF passive probe more than doubles the
    4.7 pF load on that node. The drive follows the amplitude at OSC_IN.
- **Not verified:** AN2867 (the source of the REXT/ESR rule) is not in `hw/datasheets`. The 130 µW figure is an
  upper bound: the G0's HSE has no amplitude control, but the real swing and ESR are usually lower. A 30 % overdrive
  at worst-case ESR mainly costs ageing and frequency stability, not function.
- **Proposed fix (pick one before the order):**
  1. A 3225 8 MHz 12 pF crystal rated ≥ 200 µW on the same land pattern, with the drive check put back in `checks()`.
  2. Keep Y801 and rewrite MC-04:
     - REXT ≤ 180 Ω;
     - drive measured with a crystal-lead current probe or a ≤ 1 pF active probe on OSC_IN, with a pass/fail limit;
     - the drive line back in the calc report as a documented exceedance.

  In both cases firmware enables the clock security system (CSS). An HSI48 + CRS fallback for USB is not available:
  ADR 0010 and the pin-map check forbid CRS because the G0B0 lacks it.

### S3 should-fix: buffer over its absolute maximum in the pin 2-on-pin 4 fault (FP-12)

- **Fact:** with Servo V+ on pin 4 while a low is sent, Q901 acts as a follower and R914 sets the current.
  (3.415 − 0.8 V) / (47 Ω · 0.99) = **56 mA**, against the SN74LVC1G126's ±50 mA continuous absolute maximum
  (datasheet p4 §5.1).
- **What the calc does:** `hw/calc/flat_panel.py:390` passes by multiplying with `TX_LOW_DUTY` = 0.05 (an
  assumption, `:91`). An absolute maximum cannot be averaged (SCH-ELE-01 allows 80 %, so 40 mA). With S1 unfixed,
  the low lasts the whole packet anyway.
- **No value fixes it alone:**
  - R914 68 Ω gives 39 mA but a bus low of 0.52 V, over the STS3215's 0.45 V.
  - Pull-ups of 2 × 3.3 kΩ fix the low but stretch the edge to 252 ns, over 250 ns.
- **Proposed fix:** record an approved deviation in REQ-FP: 56 mA per low bit, fault only, at most three packets
  (FP-14). Replace the 0.05 duty with the real timing once S1 is settled. Bench check: one board, pin 2 bridged to
  pin 4 at 12 V, three packets, U903 still works afterwards.

### S4 should-fix: order the board with edge rails; no fiducials

- **Fact (board audit):**
  - 15 connectors reach past the 99.05 × 118.05 mm outline: J1, J2, J3 by 1.47 mm; J6–J8 and J11–J13 by 1.37 mm;
    J4, J5 by 1.22 mm; J17, J18 by 0.97 mm.
  - J9 and J10 sit 0.08 mm inside the edge. D1901 and D1903 sit 0.5 mm in, D1902 0.7 mm.
  - There are no fiducials on the board (already noted on 2026-11-29, section 3).
- **Why it matters:** parts that overhang the edge cannot run on JLC's SMT conveyor without process edges. J2 (USB-C)
  and J3, J4, J5 (SMD jacks) are machine-placed and overhang. Global fiducials are what JLC's DFM asks for; rails
  carry panel fiducials and tooling holes.
- **Proposed fix, no copper change:**
  - Order with **5 mm edge rails** on the two long sides (or a 1×N panel with rails), with JLC's panel fiducials and
    tooling holes on the rails. Confirm in JLC's DFM preview that the overhanging parts sit on a rail side or in a
    break-away gap.
  - If you want on-board fiducials anyway: three 1 mm dots in an L, ≥ 3.35 mm from the edge. That is a board edit
    and needs your OK.

### S5 should-fix: firmware-facing documents still on the old pin map

The pin map itself is right: `pinmap.py --check` passes, and all 64 U801 pins in the hand schematic match `UpBox.ioc`
and `hw/pins/mcu_pins.json`. PD5 reaches `/TMC_UART` through R806, as designed. But the text a firmware author will
read first is stale:

| File | Says | Netlist and `.ioc` |
|---|---|---|
| `fw/pinmap/README.md:39-48` ("The assignment") | I2C1 on PB6/PB7, PC12 PGD, PC8 UVLO latch, PD9 INA ALERT, PC6 STEP1, PC11 ENN, PC1 Light PWM, PB10 tach | I2C2 PB13/PB11, PD4 PGD, PD0 latch, PD3 ALERT, PA6 STEP1, PC12 ENN, PC1 `SERVO_DE`, PC11 tach |
| `docs/requirements/REQ-MCU-controller.md:47` (MC-16) | PB15 `IN_DEW4`, PA8 `STEP3`, PD0 `DEN_EXT`, PD2 `ENN_EXT` | PB15 `STEP_EFUSE_EN_EXT`, PA8 `IN_PO3_1`, PD0 `HSWAP_UVLO_LATCH`, PD2 `IN_DEW2` |
| `REQ-MCU-controller.md:75-90` (open point 7, bootloader table) | old map (PC11 `ENN_BASE`, PD0 `DEN_EXT`, …) | current map |
| `REQ-SN-sensors.md:31,70` | "the MCU's I2C2 pins connect straight" | I2C3 (PB3/PB4) through R405/R406 100 Ω |

**Re-checked with the current map:** all four UCPD dead-battery pull-downs are safe (eFuse off, outputs off, latch
released). Every ROM-bootloader pin state in AN2606 p265–267 is safe:
- PA6 STEP1 with ENN high;
- PB10 and PD0 at 0.55 V through R1303 and R204;
- PB13 SPI2_SCK pull-down against the 2.2 kΩ on I2C_INT_SCL.

So only the documents need updating. **Proposed fix:** update the four places. The `UpBox.ioc` CubeMX re-save from
the last review (PC1 was added as text) is still not done: the last commit to `fw/pinmap` is 8320201 (2026-11-29),
and `functionlistsort` still names I2C1. Do the re-save in the same change.

## 3. Open points from the 2026-11-29 review

| Point | Status 2026-12-01 |
|---|---|
| `copper.json` rerun after the eFuse copper change | **Done.** Re-solved in c0a2021; `board_sha256` 3d8e2dcf… equals the committed board. |
| PB-08 | Passes: 49.17 °C typical, 50.40 °C design case, 50.46 °C 3-minute move (accepted ≤ 50.5 °C), 47.93 °C Extension case. |
| PB-10 | **Still open:** 0.192 W against 0.14 W (strict xfail in `test_power_budget.py`). REQ-PB line 43 still says 0.188 W. See N1. |
| Servo bus driver | Not bench-tested. S1 and S3 add two reasons to do it before the order. |
| `UpBox.ioc` CubeMX re-save | Not done (S5). |
| Hand checks 5.1–5.7 (XT60 sample, Same Sky mapping, LCSC vs MPN, rotation in the CPL preview, tenting, I2C rise, FP ESD) | LCSC vs MPN is now done: 0 mismatches against JLC's live data and 0 against `parts.toml` (`partscheck.py`: 0 violations). The other six are still open; they are hand checks. |
| U203 pin 7 | Fixed in d7a9968 (confirmed by the parity check). |

## 4. Notes

- **N1 PB-10:** the spine at 0.192 W is the copper figure behind PB-08, which passes. PB-10 has no independent
  consequence. Proposal: raise the PB-10 limit to 0.20 W and record that, or keep the xfail. Update REQ-PB lines 43–44
  (0.188 W; the 50.28 °C move figure is older than the current 50.46 °C).
- **N2 ERC:** 105 `label_dangling` errors, all on the root sheet and all **excluded**: plain `kicad-cli sch erc`
  reports 0 violations. The baseline count of 105 came from `--severity-all`, which lists excluded items too.
  - The exclusions are carried over: `base_unit_unlocked.kicad_pro` holds the same 106 entries as
    `hw/base_unit/base_unit.kicad_pro`. One entry is stale: 106 entries against 105 violations.
  - Each of the 49 labels belongs to a single netlist net with 2–19 nodes across the sheets, so none of them breaks a
    connection. They are the known root-sheet exclusions, not real problems.
- **N3 Layer stack:** the board file's stackup lists 35 µm on all four copper layers with 0.48 mm dielectrics, which
  is KiCad's default. The design and `copper.json` assume JLC's standard 1 oz outer and **0.5 oz inner**
  (`board.toml:61`, REQ-PB line 43). Order 4-layer, 1.6 mm, 1 oz outer / 0.5 oz inner (JLC default). The USB pair
  width assumes JLC's 7628 stack (`board.toml:173`): pick JLC04161H-7628 if impedance matters. Optionally set the KiCad
  stackup to match, so a future gerber/impedance export is not misread.
- **N4 Vias and drills:** 1290 vias, all through. 866 are 0.3/0.45 mm and 424 are 0.3/0.6 mm, so **0 surcharge
  vias** under JLC's rule (hole ≥ 0.3 and pad ≥ 0.4).
  - Smallest PTH: 0.3 mm (32 thermal holes in U1601/U1701 pad 29, 0.5 mm pads).
  - Other drills: 0.6–2.7 mm. NPTH 0.65–3.2 mm, all ≥ JLC's 0.5 mm minimum.
  - Minimum track 0.127 mm (≥ 0.09 mm multilayer). Minimum zone width 0.127–0.2 mm.
  - Vias are tented both sides. The TMC2209 exposed-pad holes are pad holes, so they stay open. They wick some solder
    at 0.3 mm (accepted under #174). Decide "tented" in the order form to match the files (last review 5.5).
- **N5 Assembly side:** all 331 footprints are on F.Cu, so single-sided assembly and Economic PCBA are possible.
- **N6 Through-hole parts:** 11 refs need hand soldering, 78 joints per board: J1, J6–J8, J9/J10, J11/J12, J13, J14,
  J16. J15, J17 and J18 are DNP.
  - J14's socket (C25503128) has only 13 in JLC stock and no alternative: buy it outside JLC.
  - If these 7 lines go on the JLC BOM, they pay 7 × $3.07 / 5 = **$4.30/box** in fees. Keep them as a hand-fit
    list off the JLC BOM and CPL (DIY3-01). Whether Economic PCBA accepts a BOM without them was not checked.
- **N7 Cost:** 38 unique Extended lines assembled, giving **$23.33/box** in fees.
  - Order-ready baseline (B1 option b, B2 swap): about **$82.1/box**; $77.8/box with N6.
  - The last recorded baseline was $77.32 with 36 fee parts (2026-10-28).
  - `partscheck.py` prints 46 "setup-fee parts" because it counts the 8 Preferred lines (`class != "basic"`). Preferred
    lines pay no fee under the cost rule, so the tool over-reports by $4.91/box. Fix the tool's rule to
    `class == "extended"`.
- **N8 Cheaper options the DIY review found (all schematic changes, none recommended now):**
  - **Q901 BSS138 → 2N7002** (Basic, already on the BOM): −$0.64/box. VGS(th) up to 2.5 V with the gate at +3V3
    hurts the edge FP-12 already struggles with, and the driver is untested. Not before the bench test.
  - **FUSB 0.5 A PTC → the 1 A fuse C45157:** −$0.58/box. A resettable 0.5 A becomes a one-shot 1 A. Not
    recommended.
  - **Y801 back to the Basic 5032 C115962:** −$0.56/box, and it would also settle S2 (300 µW part). It undoes the
    2026-11-30 board-space decision. Worth weighing together with S2.
- **N9 Crystal load capacitance (MC-04):** 4.7 pF ‖ 4.7 pF + 10 pF stray = 12.35 pF, inside 10 %. That only holds
  because the stray equals DS13560's "rough estimate". The traces are short (PF0 8.8 mm, PF1 3.0 mm + R802 + 9.5 mm,
  F.Cu), so a 3–7 pF stray is likely and CL comes out 4–6 pF low. The effect is about +100 to +175 ppm, far inside
  USB full-speed's ±2500 ppm, and it lowers the drive (S2). Keep 4.7 pF. Restate MC-04 as total frequency error
  instead of "CL within 10 %".
- **N10 Crystal alternative C2842191 (Hosonic):** not in the calc, and no datasheet in `hw/datasheets`
  (`parts.toml:707`). Its gm_crit passes (ratio 0.30 with ESR 200 Ω), but its drive rating is unknown. Add the
  datasheet and run MC-04 for it, or drop the alternative. `parts.toml` C2682775 says ±10 ppm; the datasheet gives
  ±10 ppm at 25 °C and ±20 ppm over temperature.
- **N11 Test points for bring-up:** 12 pads cover VIN_RAW, +12V_TAP, +12V_IN, +3V3, VMOT, GND ×3, HSWAP_PGD,
  INA_ALERT, the stepper eFuse FLT and CASE.
  - FAN_VP, FP_12V and VBUS have no pad, but they can be probed at J16, J13 and J2.
  - SWD is J15 (DNP, JST PH: GND, SWCLK, SWDIO), with no NRST or VTref. Connect-under-reset is not possible.
    First programming goes through the ROM USB DFU on a blank part.
  - Fit J15 by hand on the prototype boards.
- **N12 Mounting:** H2 and H3 are the only holes: 3.2 mm NPTH at (117.5, 57.8) and (117.5, 134.8), for the Extension
  standoffs (ADR 0011). The board itself rides in the 1455L1201's slots.
- **N13 Silkscreen pin 1:** every polarised part has footprint silk. The three TPS259470 (RPW0010A, the project
  footprint `hw/lib/UpBox.pretty/Texas_RPW0010A_VQFN-HR-10_2x2mm_P0.5mm.kicad_mod:101-109`) mark pin 1 only with a
  0.34 mm tick of 0.12 mm line, under JLC's 0.15 mm minimum. It may not print. That matters for hand rework, not for
  JLC placement, which uses the CPL. Check the rotation of these three in the CPL preview (last review 5.4).
- **N14 BOM hygiene:** before exporting the BOM:
  - normalise the value strings of C25744 ("10k" / "10k 1%") and C17928 ("1R" / "1R 1%"), so lines don't split;
  - 42 `parts.toml` entries are orphans (for example C22395555 MMSZ5234B, replaced by BZT52C6V2S in the package
    audit). Harmless.

## 5. Checked and fine

- **Parity:** generated `hw/base_unit` and `hw/base_unit_hand` schematics have 328 parts each, identical values and
  connectivity. The board adds H2, H3 and LOGO1.
- **BOM fields:** every placed part has an LCSC number, an MPN matching `parts.toml` and a footprint of the approved
  package (`partscheck.py`: 0 violations). Live JLC class matches `parts.toml` on all 136 codes looked up.
- **Calc suite:** 529 pass, 1 expected fail (PB-10).
- **Pin map:** `pinmap.py --check` OK (59 MCU pins against the G0B1 and G0B0 pin data); 16 pin-map tests pass; 64/64
  U801 pins match the `.ioc`.
- **Changes applied after 2026-11-29, re-derived by the strict review and spot-checked:**
  - J1: pad 1 GND under "−", pad 2 VIN_RAW under "+".
  - R204 and R1303 4.7 kΩ: 0.55 V worst case against the bootloader pull-ups.
  - D1601, D1701, D1802 BZT52C6V2S: inputs read 3.16 V high; 6.6 V clamp under the pins' 7.22 V limit.
  - R1020 5.6 kΩ: LED sink 147.0–170.8 mA full scale.
  - R405/R406: SN-04 low 0.56 V.
  - Case bond 1 MΩ ‖ 100 nF.
  - C209–C211 and C307 present.
  - Servo bus as built: low 0.42 V with 1 mA from the servo, edge 197 ns, Q901 blocks pin 2 on pin 4 at 0.30 of
    its VDS.
- **Crystal:** Y801 pinout and land pattern match the datasheet (pads 1/3 crystal, 2/4 GND); R802 sits between PF1
  and the crystal / C806 node. gm_crit 0.341 mA/V = 0.227 of Gm max.
- **Logic power and input protection spot checks:** LM5069 UVLO turn-on ≤ 10.66 V; circuit-breaker VCL 48.5–61.5 mV
  matches the calc; TPS560430 +3V3 3.223–3.415 V.
- **I2C:** addresses 0x20, 0x40, 0x44 and 0x50 don't clash. The rise time is still an estimate (last review 5.6).

## 6. Agent findings changed or dropped

- **Strict STRICT-01** was graded blocker. It is **S1 (should-fix)** here: the board works with push-pull firmware
  and needs no copper change. It stays a reason to bench-test before ordering.
- **Strict STRICT-02** proposed an HSI48 + CRS fallback for USB. Dropped: CRS is excluded by ADR 0010 and by the
  pin-map check, because the G0B0 lacks it. CSS stays in.
- **DIY STK-3 to STK-7** (stock above need) are folded into B2 and N6.
- **DIY DIY3-01 to DIY3-04** are in N6 and N8. None is a correctness issue.

# Front-panel jacks to Same Sky: research

Research for [#194](https://github.com/xlazam01/Upbox/issues/194): replacing the no-name jacks (Ambient Sensor J3, Dew Probes J4/J5, Dew Channels J9/J10) with Same Sky (formerly CUI Devices) parts that a builder can buy from Mouser, Digi-Key or TME and solder by hand. Nothing in the design changes until MartinLaza decides from this note. Any change then goes through the G2 reopen batch (#173).

Researched 2026-10-30. Revision 2 (same day) follows MartinLaza's picks:
- Ambient: **SJ1-42534-SMT-TR**.
- Dew Probes: the mono **MJ1-3510-SMT-TR**.
- Dew Channels: a deeper look at whether **RCJ-04** is the AV-5's body.

Revision 3 (same day) records what MartinLaza then decided and what was built on `feat/dew-probe-mj1-194`:
- Dew Probes use **MJ1-3510-SMT-TR** on the **stereo SJ1-351x-SMT land pattern**, so the stereo SJ1-3515-SMT-TR fits too (§2.1).
- RCJ-04's two front studs **need holes**. That withdraws revision 2's "one footprint for both" (§3.2).
- Dew Channels become RCJ-04 plus an overlapping Micro-Fit 2×1 option (#188). H2 moves left to make room for Dew Probe 1's clamp.

Source tags follow the pcb-layout skill:
- **[CITED]**: I opened the owning source (the Same Sky datasheet, the JLC/LCSC parts backend, a distributor page, a repo file).
- **[VERIFY]**: the source was secondary or the drawing is ambiguous, so check it on a sample or with the vendor.
- **[INFERENCE]**: I derived it, with the working shown. Dimensions marked "scaled" were measured off the drawing, not read from a dimension.

Board coordinates are the `board.toml` frame: back edge y = 0, front edge y = 118.

The Same Sky datasheets are **linked, not stored** in `hw/datasheets/`. Same Sky's terms of use say site content "may not be copied, modified, or reproduced without prior written consent" (sameskydevices.com/terms-of-use, read 2026-10-30).

## 0. Summary

1. **Ambient: SJ1-42534-SMT-TR works.** It is a 2.5 mm, 4-conductor (TRRS) jack with no switch, rated 12 V dc / **1 A**. Revision 1 said 300 mA / 16 V; that came from a listing and is wrong [CITED SJ1-4253X-SMT p1]. Digi-Key has 53,019 in stock; JLC has 60 (C4992566, Extended). The land pattern is unlike the PJ-242's: 10.5 mm over the side tabs against 6.2 mm. J3 has to move about 0.5 mm right to clear J11, and the Ambient Sensor block has to move about 3 mm right (§1).
2. **Dew Probes: MJ1-3510-SMT-TR works with the probe plugs.** It is a 3.5 mm mono jack (tip, sleeve and a tip switch), rated 12 V dc / 1 A.
   - A TS plug works fully. On a TRS plug the ring touches nothing, but the NTC sits between tip and sleeve, so the reading is the same.
   - The #38 "rings grounded" rule no longer applies, because there are no ring contacts.
   - The axis is **2.5 mm** above the board, the same as the PJ-320D, so the front-plate holes do not move.
   - Two drawbacks. Its tip pad comes out on the +x side at J4, which runs Dew Probe 1's clamp into the H2 keep-out, as the SJ2-35364B did. And **JLC has 0 in stock**; Digi-Key has 2,708 (§2).
   - Revision 3: built on the stereo SJ1-351x land pattern. MJ1-3510's pads land on three of its five pads, and the stereo SJ1-3515-SMT-TR (397 at JLC) fits as the alternative. H2 moved left, so the clamp sits above the new tip pad (§2.1).
3. **RCJ-04 and AV-5 are the same body.**
   - Both are 10 × 10 mm with an Ø8.3/8.4 barrel about 9.4 mm long, 13 mm tall, and a 1.5 mm foot at each front corner.
   - The axis is 8.0 mm above the foot bottoms and 6.5 mm above the body floor.
   - The pins match in shape and direction. The positions differ slightly: 4.0 / 8.5 mm behind the face against 4.4 / 8.3.
   - The difference is the recommended layout. RCJ-04 adds two rectangular holes so the feet drop into the board, which lowers the axis to 6.5 mm. The AV-5 drawing has no foot holes, so its feet sit on the board at 8.0 mm.
   - ~~A footprint without the foot holes takes either part.~~ **Withdrawn in revision 3.** RCJ-04 has nothing under the rear of its body, so without the stud holes it would stand on its front studs and tilt. The studs need holes (§3.2).
   - RCJ-04 still states no current or voltage rating, so the #30 accepted risk is unchanged.
4. **Fees do not change.** Each swap replaces one Extended part with another, so the fee stays at 3 × $3.07 per batch for these jacks. Ambient plus Dew Probes adds about **$2.70 per box** at JLC prices (§5).

## 1. Ambient Sensor (`AMBIENT`, J3): SJ1-42534-SMT-TR

**Today:** XUNPU PJ-242, 2.5 mm TRRS, SMD, C49284719 (alt HOOYA PJ-242-X, C19190913). Rated DC 30 V / 0.5 A [CITED hw/datasheets/xunpu-pj-242-datasheet.pdf]. Required 33 mA (`connectors.toml`).

Datasheet: <https://www.sameskydevices.com/product/resource/sj1-4253x-smt.pdf> (rev 1.07, 09/12/2024; product re-engineered in rev 1.06, 11/21/2022).

| Item | Finding | Tag |
|---|---|---|
| MPN | **SJ1-42534-SMT-TR**: series SJ1-4253X, switch option 4 = no switch, TR = tape and reel (1,000/reel) | [CITED] p1 part-number key, p3 |
| Conductors | 4: pin 1 sleeve, 2 tip, 3 ring 1, 4 ring 2. Pins 5 and 6 are "NP" on this model (tip and ring switches on -42535TS / -42536). Mating plug Ø2.5, 11 mm. Contact order from the mouth: 1, 4, 3, 2 | [CITED] p2 pin table and plug drawing |
| Ratings | 12 V dc, **1 A**, 50 mΩ to the plug (30 mΩ closed circuit), 100 MΩ, 500 V ac, −25 to 85 °C, 5,000 cycles, PA9T UL94V-0. **30× margin** on the 33 mA required | [CITED] p1 |
| JLC / LCSC | C4992566, **Extended**, **60** in stock, $1.83 (1) / $1.53 (10). -42535TS (C4991678) and -42536 (C4992860) are listed with 0 stock | [CITED] JLC parts backend, 2026-10-30 |
| Distributors | Digi-Key **53,019** in stock, $1.57 (1) / $1.34 (10), Active, 13-week factory lead | [CITED] digikey.com product 659908, 2026-10-30 |

**Body** [CITED p2]:
- 8.0 wide, 10.5 over the side tabs, 4.45 tall.
- 9.5 long plus a 2.5 nose, Ø5.0.
- The axis height is not dimensioned. From the front view it is about the middle of the 4.45 [INFERENCE, VERIFY on a sample].

**Land pattern** [CITED p2 "Recommended PCB Layout, Top View"]. The reference line is the body face, and positions are measured behind it:

| Pad | Contact | Size (across × along the axis) | Behind the face | Across the axis |
|---|---|---|---|---|
| #4 (two pads) | ring 2 | 2.5 × 2.0 | 2.5 | ±4.5 (inner edges 6.5 apart) |
| #2 | tip | 2.5 × 1.5 | 6.5 | −3.9 (scaled) |
| #3 | ring 1 | 2.5 × 1.5 | 6.5 | +3.9 (scaled) |
| #5 / #6 | NP on -42534 | 2.5 × 1.5 | 9.0 | ∓2.75 (5.5 between centres) |
| #1 | sleeve | 1.5 × 2.5 | 8.75 (pad runs to 10.0) | 0 |
| 2 × Ø1.5 holes | locating posts | | 2.0 and 6.5 | 0 |

The ±3.9 position of #2/#3 is scaled from the drawing [VERIFY against Same Sky's "PCB Footprint" download]. Lay #5/#6 as unconnected pads, so -42535TS / -42536 fit as alternatives. Their switch pins would then touch nothing [INFERENCE].

**Pads at J3** [INFERENCE]: J3 has its mouth at −y, which is the drawing's orientation, so there is no rotation.

| Position at J3 | Pad | Net |
|---|---|---|
| front, both sides | #4 ring 2 | AMB_SCL |
| middle, −x | #2 tip | AMB_VDD |
| middle, +x | #3 ring 1 | AMB_SDA |
| rear, centre | #1 sleeve | GND |
| rear, ±x | #5, #6 | not connected |

**Footprint and placement** [INFERENCE from `board.toml` and the KiCad 10 Micro-Fit footprint]:
- **Edge:** keep the nose tip where the PJ-242's is, at y −1.2. The body face then sits at y 1.3 and the body runs to about y 11.3, against 10.9 today.
- **Width:** the pads span the axis ±5.75. At x 72.375 the left pads reach x 66.6, but **J11's courtyard ends at x 66.68** (KiCad's Micro-Fit 43045-0600 courtyard runs to +10.08 from pin 1). J3 has to move to about **x 72.9**.
- **Ambient Sensor block:** the right pads then reach about x 78.65, against the block rect [76, 4, 84.5, 15], with UESD at (78.3, 6.6). The block moves to start at x ≈ 79 and is left 5.5 mm wide. Whether UESD, its caps and the current limiter fit in 5.5 × 11 mm, or the rect has to grow, is a placement pass. Run that pass with the pcb-layout skill, including the placement review [VERIFY].
- **Escapes:** VDD and SDA leave from the middle row, SCL from the front row (both sides, joined under the body or on In2). GND leaves from the rear centre pad. That differs from `docs/layout/ambient_sensor.md`, so the escapes are re-routed.
- **Plate hole:** nose Ø5.0 against Ø4 class today. The back-plate hole grows, and its height waits on the sample [VERIFY].
- **Panel mismatch:** `board.toml` puts J3 on the **back** edge, while `connectors.toml` and CONN-connector-list say `panel = "front"`. This note follows the board (§7).

**Pin mapping (layout gate #79):** use KiCad's `Connector_Audio:AudioJack4` symbol, the one the Dew Probes use today. Name the project footprint's pads after its pins: S = #1, T = #2, R1 = #3, and R2 for both #4 pads. Leave #5/#6 unnamed. The `build.py` map becomes `{"T": "AMB_VDD", "R1": "AMB_SDA", "R2": "AMB_SCL", "S": "GND"}`, and the project symbol `UpBox:PJ-242` drops out. The mapping comes from a manufacturer pin table, so the PJ-242 "verify on a sample" item (#19) closes.

**Alternatives:** PJ-242 / PJ-242-X do not fit this land pattern. SJ1-42535TS-SMT-TR and SJ1-42536-SMT-TR do, through the NC #5/#6 pads, but JLC has 0 of either. Record `alt_lcsc = "C4991678"`, noting it is the same land pattern [INFERENCE].

### 1.1 Also considered

| Part | Why not first choice |
|---|---|
| SJ-252x-SMT (the #194 proposal) | 3 conductors (TRS): it can't carry VDD, SDA, SCL and GND [CITED SJ-252X-SMT p2] |
| SJ2-25414D-SMT-TR | 4 conductors, 1 A / 12 V, and its land pattern is close to the PJ-242's (columns 1.7 / 5.4 / 9.1 against 1.7 / 5.4 / 9.2), so J3 and the block would not move. But Digi-Key holds 866 against SJ1's 53k, and it costs about the same ($1.55 at JLC, 96 in stock, C4992008) [CITED]. Keep it as the fallback if the Ambient block won't fit beside a 10.5 mm wide jack |

## 2. Dew Probes 1-2 (`DEW_PROBE_BASE`, J4/J5): MJ1-3510-SMT-TR

**Today:** SHOU HAN PJ-320D, 3.5 mm 4-pole SMD, C431535 (alt PJ-342, C668606), KiCad `Connector_Audio:Jack_3.5mm_PJ320D_Horizontal`. Rated 1 A (JLC listing). Required 0.33 mA (#38). Cable: "3.5 mm TS/TRS plug on the probe" (`connectors.toml`).

Datasheet: <https://www.sameskydevices.com/product/resource/mj1-3510-smt.pdf> (rev 1.03, 09/12/2024; re-engineered in rev 1.02, 12/12/2022).

| Item | Finding | Tag |
|---|---|---|
| MPN | **MJ1-3510-SMT-TR**: 3.5 mm, right angle, SMT, gold flash, 600/reel. One model, no variants | [CITED] p1–p3 |
| Conductors | pin 1 sleeve, 2 tip, 10 tip switch (touches the tip with no plug in). Mating plug Ø3.5, 14 mm | [CITED] p2 |
| Ratings | 12 V dc, **1 A**, 50 mΩ to the plug (30 mΩ to the shunt), 100 MΩ, 500 V ac, −25 to 85 °C, 5,000 cycles. The same 1 A as stored today, now from a datasheet | [CITED] p1 |
| JLC / LCSC | C4992325, **Extended**, **0 in stock**, $0.77 listed | [CITED] JLC parts backend, 2026-10-30 |
| Distributors | Digi-Key **2,708** in stock, $1.56 (1) / $1.32 (10), Active, 12-week factory lead | [CITED] digikey.com product 659909, 2026-10-30 |

**Plugs and #38** [INFERENCE from the p2 section A-A and plug drawing]:
- **TS plug:** tip goes to #2, sleeve to #1. Fully correct.
- **TRS plug:** the jack's sleeve spring sits 4.5 mm in from the nose front. On a standard TRS plug that point is on the sleeve, so tip and sleeve still connect and the ring touches nothing. The probe NTC is tip to sleeve, so the reading does not change.
- **TRRS plug** (a phone headset cable): the 4.5 mm point may land on ring 2. It is not a supported cable.
- Check a TRS plug in a sample [VERIFY].
- **#38 effect:** #38 grounded rings 1 and 2 so a TRS plug's ring could not float on a board contact. With a mono jack there is no ring contact on the board at all. The rule changes from "rings grounded" to "no ring contacts". MartinLaza should confirm that, since #38 was a recorded decision.
- **Tip switch (10):** leave it unconnected. An empty jack then reads as an open NTC, the same as today.

**Body** [CITED p2]:
- 15.0 long, of which the nose is 3.0 (Ø5.0 ± 0.15).
- 12.0 over the SMT legs; the body runs 5.0 / 4.5 either side of the axis.
- 5.0 tall, **axis 2.50 ± 0.15 above the board**.
- Two Ø1.5 locating pegs on the axis, 3.0 and 9.0 behind the face.

**Land pattern** [CITED p2 "Recommended PCB Layout, Top View"]. The "Connector Edge" is the body face, and positions are measured behind it:

| Pad | Contact | Behind the face | Across the axis (mouth up, as drawn) |
|---|---|---|---|
| #1 | sleeve | 2.8 | **+** side, inner edge 3.60 from the axis, 3.0 wide → centre +5.1 |
| #10 | tip switch | 4.9 | **−** side, inner edge 3.10 from the axis, 3.0 wide → centre −4.6 |
| #2 | tip | 9.3 (9.0 to the peg) | − side, centre −4.6 |
| 2 × Ø1.8 holes | pegs | 3.0 and 9.0 | 0 |

Pad lengths along the axis read 2.0 (#1, #2) and 1.5 (#10) [VERIFY against the "PCB Footprint" download].

**Placement at J4 / J5** [INFERENCE from `board.toml`: J4 axis x 26.74, J5 axis x 55.92, rotation 90 so the mouth points to +y]:
- **Edge:** keep the nose tip at y ≈ 119.45, as #185 placed it. The face then sits at y 116.45 and the body runs back to y 104.45, about where the PJ-320D's rear is (104.65).
- **Pads at J4:** the jack turns 180° from the drawing.
  - Sleeve #1: x 21.6, y 113.65.
  - Tip switch #10: x 31.3, y 111.55.
  - **Tip #2: x 31.3, y 107.15.**
  - The pads span x 20.1–32.9, which clears J9 (courtyard to x ≈ 17.4) and J10 (from x ≈ 36.1).
- **J4 clamp:** today's tip pad is at x 23.5. The tip moving to +x is the same conflict the SJ2-35364B had. DP-L1 puts UESD (USBLC6-2SC6, courtyard about 5.5 × 4.2 mm) straight above the tip pad, which is now x ≈ 29–34, y ≈ 99–104. That is **inside the H2 keep-out [27, 95.5, 34, 102.5]**. The free band between the keep-out (y 102.5) and the jack body (y 104.45) is under 2 mm, too small for a SOT-23-6. The options:
  - (a) Move H2 (`locked = false`, #98). It is the Extension's standoff, so this touches #98/#185.
  - (b) Run a 7–8 mm tip trace back to today's clamp spot. That breaks DP-L1 (clamp first).
  - (c) Keep the PJ-320D on J4 only. That adds a second unique part ($3.07 per batch).
- **J5:** the tip moves to x ≈ 60.5. The pads reach x 62.0, the edge of Stepper_Channel_2's rect (x 62). Dew_Probe_2's `at` moves about 7 mm right, and its parts stay left of x 62 [VERIFY in a placement pass].
- **Front plate (#96):** the axis stays at 2.5 mm and the nose is Ø5.0, so **the plate holes don't change** (the PJ-320D's are at 2.5 mm).

**Pin mapping (#79):** KiCad 10 has `Connector_Audio:AudioJack2_SwitchT` (pins T, S, TN). Name the project footprint's pads T = #2, S = #1, TN = #10, then map `{"T": f"PROBE{c}", "S": "GND"}` with TN not connected. KiCad has no MJ1-3510 footprint, so it is a project footprint in `hw/lib`.

**Alternatives:** PJ-320D / PJ-342 don't fit (4 pads in two rows, different pegs). Record `no_alternative`. **JLC has no stock**, so a JLC-assembled board needs global sourcing or a consigned part. The other route is DNP with the builder hand-soldering. The pads sit wholly outside the body, so that is easy [INFERENCE].

### 2.1 Stereo sibling and what was built (revision 3)

SJ1-351X-SMT (datasheet 09/12/2024, <https://www.sameskydevices.com/product/resource/sj1-351x-smt.pdf>) has the MJ1-3510's body and the same "Connector Edge" reference [CITED p2]:
- Pads #1 sleeve (+x, 2.8), #10 tip switch (−x, 4.9) and #2 tip (−x, 9.3) are where the MJ1's are.
- It adds #11 ring switch (+x, 6.1) and #3 ring (+x, 9.0).
- It is rated 12 V dc, 1 A, like the MJ1 [CITED p1].
- Models: SJ1-3513 (no switch), -3514 (tip switch), -3515 (tip and ring switches).
- JLC holds **397 SJ1-3515-SMT-TR (C22359767)** and 0 of the others [CITED JLC backend, 2026-10-30].

Built:
- **Footprint:** `UpBox:Jack_3.5mm_SameSky_SJ1-351x_Horizontal`, all five pads, symbol `AudioJack3`. T = #2 → PROBEn, S = #1 → GND, R = #3 → GND (#38 for a stereo jack). The switch pads have no number, so no net.
- **Parts:** MJ1-3510-SMT-TR (C4992325) is the fitted part. SJ1-3515-SMT-TR is its `alternative`, which covers JLC's missing MJ1 stock. A schematic note beside J4/J5 says both fit and mono is preferred.
- **Placement:** J4 and J5 are rotated 180° with the nose tip where the PJ-320D's was (y 118.95). H2 moved to (23.7, 99), and the Dew Probe 1 block to the new tip pad. UESD.1 is 4.77 mm from the tip pad (DP-L1, was 4.8).

### 2.2 Also considered: SJ2-35364B-SMT-TR

4 conductors with a tip switch, 1 A / 12 V dc, JLC C4991888 (100 in stock, $1.98 at qty 10). Digi-Key shows no stock and a 9-week lead [CITED]. It has the same +x tip-pad problem at J4. Its axis is about 2.1 mm high, so the plate holes would drop 0.4 mm. MJ1-3510 is cheaper, keeps the plate holes, and has Digi-Key stock. The SJ2 only wins if JLC stock matters more than the #38 ring rule.

## 3. Dew Channels 1-2 (`DEW_BASE`, J9/J10): RCJ-04 against AV-5

**Today:** BOOMELE AV-5, RCA, right angle, THT, C18080, no alternative, footprint `UpBox:RCA_BOOMELE_AV-5_Horizontal`. `rated_a = 1.0` is borrowed from the CUI RCJ-01 datasheet. `required_a = 1.65` (#30, 1.5 A × 1.1 trip), accepted risk. #188 asks whether PO-10's 3 A PWM case becomes the connector requirement.

Sources:
- RCJ-04 datasheet <https://www.sameskydevices.com/product/resource/rcj-04.pdf> (rev 1.07, 10/15/2026, "updated drawing").
- AV-5 drawing AVK8 3.662.0005 (2006-10-23), `hw/datasheets/boomele-av-5-rca-datasheet.pdf`.

### 3.1 Side by side

| | AV-5 [CITED drawing] | RCJ-04 [CITED p2] |
|---|---|---|
| Body width × depth | 10 × 10 (19.3 overall − 9.3 barrel) | 10 × 10 |
| Barrel | Ø8.4 × 9.3 | Ø8.3 ± 0.1 × 9.4 |
| Height | 13.1 (5.1 above the axis + 8) | 13 |
| Axis to foot bottom | **8** | 6.5 + 1.5 = **8.0** |
| Axis to body floor between the feet | ≈ 6.45 (scaled) | **6.5** |
| Front corner feet | ≈ 1.4 wide × 1.6 tall (scaled) | 1.5 wide × 1.5 tall |
| Front pin (shell spring) | 4.4 behind the face, blade 2 wide across the axis, t 0.4 | 4.0 behind the face, blade 2 wide across the axis |
| Rear pin (centre contact) | 8.3 behind the face, along the axis, t 0.3 | 8.5 behind the face, along the axis, hooked |
| Pin length below the foot bottom | 3.2 / 4.5 | 2.5 / 2.4 |
| PCB holes | slot 2.5 × 1.5 (front), slot 2.2 × 1 (rear) | slot 2.5 × 1 (front), slot 1 × 2.5 (rear), **plus 2 rectangles 1.8 × 1.7 at the front corners** (10.3 outer / 6.7 inner, 0 to 1.7 behind the face) |
| Contact plating | Cu/Sn (QSn6.5-0.1) | terminal 1 nickel, terminal 2 tin (brass) |
| Housing | ABS | PBT UL94V-0, 7 colours |
| Rating | none | none (temperature −25 to 70 °C in the datasheet; Digi-Key lists −20 to 85 °C) |

**These are the same body** [INFERENCE]. Outline, barrel, feet, axis height and pin shapes agree to within the drawings' ±0.2–0.3 mm. The pin positions differ slightly: 0.4 mm on the shell, 0.2 mm on the centre.

**The axis height follows the studs, and RCJ-04's studs need holes** (revision 3, from the p2 side view):
- **RCJ-04:** only the front 1.5 mm of the body has feet below the body floor (the 1.5 × 1.5 × 1.5 studs). Behind them the floor runs flat to the rear, and only terminal 2's hook goes lower. With no holes, the jack would stand on its front studs and tip back about 1.5 mm. With the studs in their holes, the floor sits on the board and the axis is **6.5 mm**. That is why the layout draws the two 1.8 × 1.7 rectangles, and why Digi-Key lists a board lock [CITED digikey.com 408505].
- **AV-5:** its drawing gives 8 mm from the axis to the foot bottoms and draws no holes for them, so it stands on its feet at 8.0 mm. Its rear has a support that reaches the same plane.

### 3.2 What was built (revision 3)

Revision 2's shared footprint is withdrawn: a part on the wrong one sits 1.5 mm off, or tilted.

`UpBox:RCA_SameSky_RCJ-04_Horizontal`:
- Pins at 4.0 (shell) and 8.5 (centre) behind the face, slots from the datasheet.
- The studs in two **2.6 × 1.8 mm round-ended NPTH slots**, the datasheet's rectangles as routed slots that clear a square 1.5 mm stud. The slots have 0.4 mm local clearance, so the inner planes keep the 0.3 mm copper-to-edge rule.
- The body face sits **0.5 mm in from the board edge**, which leaves 0.35 mm of board in front of the slots. The barrel then crosses 8.9 mm past the edge (AV-5: 9.3).
- The axis is **6.5 mm**: the front-plate RCA holes drop 1.5 mm (`[[counterpart]]` updated, #96).

The Micro-Fit 2×1 option per channel (#188), J17/J18 as DNP footprints:
- Each sits 3.5 mm right of its RCA, towards that channel's Dew Probe jack, so each Micro-Fit is next to its own probe (J17 by J4, J18 by J5); its courtyard ends 0.07 mm short of the jack's. Its face is 0.4 mm short of the other Micro-Fits'. That keeps its Ø3 peg 0.5 mm from the RCA's stud slot.
- The first build put them 4 mm left of the RCA, which put J18 next to Dew Probe 1 (10.6 mm) rather than its own (18.6 mm); MartinLaza asked for the pairing (2026-10-30).
- Pin 1 takes a side piece of the OUT pour, 4.4 mm across, enough for the 6 A carrier. PO4/PO5 move 2.2 mm up to make room.
- A custom DRC rule lets only these two pairs overlap.

### 3.3 Also considered: RCJ-01x

RCJ-01x is the one Same Sky RCA with a stated rating: 24 V dc, **1 A**, −40 to 85 °C, 1,500 cycles. Datasheet: <https://www.sameskydevices.com/product/resource/rcj-01.pdf>, 08/12/2026 [CITED p1]. JLC has RCJ-014 (yellow) C4991844, 196 in stock at $1.69 [CITED].

It is a different body: 11.0 wide, 12.0 tall, axis 6.6, three Ø2.6 shell holes plus a centre pin. So it needs a new footprint, new plate holes, and a #188 re-check. Its stated 1 A still falls short of the 1.65 A required. It only replaces the borrowed figure with the part's own.

## 4. Footprints and alternatives at a glance

| Connector | Part | Footprint | `alternative` | KiCad symbol |
|---|---|---|---|---|
| Ambient (J3) | SJ1-42534-SMT-TR | new project footprint (p2 land pattern), #5/#6 as NC pads | SJ1-42535TS-SMT-TR (same land pattern, 0 at JLC). PJ-242 does not fit | `Connector_Audio:AudioJack4` |
| Dew Probe (J4/J5) | MJ1-3510-SMT-TR (built, rev 3) | `UpBox:Jack_3.5mm_SameSky_SJ1-351x_Horizontal`, the stereo land pattern | SJ1-3515-SMT-TR (C22359767), ring to GND | `Connector_Audio:AudioJack3` (T, R, S; switch pads without a net) |
| Dew Channel (J9/J10) | RCJ-041 (built, rev 3) | `UpBox:RCA_SameSky_RCJ-04_Horizontal` with stud slots, axis 6.5 | RCJ-043; AV-5 does not fit (stud slots, axis) | `Conn_Coaxial` (unchanged), plus J17/J18 Micro-Fit 2×1 DNP (#188) |

The Extension Module uses the same RCA and PJ-320D parts (CONN-connector-list). Whatever the Base Unit picks should carry over when the Extension comes back into scope.

## 5. Cost

Fee rule: $3.07 per unique Extended part per order batch. Batch = 5 boxes. Prices are JLC at qty 10 unless marked [CITED JLC / Digi-Key, 2026-10-30].

| Connector | Qty/box | Today $/pc | New $/pc | Δ parts $/box | Δ unique Extended | Δ fee $/box |
|---|---|---|---|---|---|---|
| Ambient | 1 | 0.244 | 1.53 (SJ1-42534) | +1.29 | 0 | 0 |
| Dew Probe | 2 | 0.054 | 0.77 (MJ1-3510, JLC list, **0 stock**) / 1.32 (Digi-Key) | +1.43 / +2.53 | 0 | 0 |
| Dew Channel | 2 | 0.136 | AV-5 stays; RCJ-041 only as the alternative (1.81) | 0 | 0 | 0 |
| **Ambient + Dew Probe** | | | | **≈ +2.72** (JLC) | 0 | 0 |

If J4 keeps the PJ-320D and only J5 takes the MJ1 (§2, option c), that adds one unique Extended part: +$3.07 per batch, +$0.61 per box.

Stock per batch: 5 ambient, 10 probe jacks. JLC covers about 12 batches of SJ1-42534 (60) and **none** of MJ1-3510. The Dew Probe then needs one of these, both unchecked [VERIFY]:
- JLC global sourcing, or a consigned part. I didn't check fees or lead time.
- DNP and hand-soldering.

## 6. Decision table

**Revision 3:** MartinLaza decided the Dew Probes (MJ1-3510 on the stereo pattern, H2 moved) and the Dew Channels (RCJ-04 plus the #188 Micro-Fit option); see §2.1 and §3.2. The rows below are the revision 2 options.

**Revision 4 (2026-10-31):** Ambient built as (b), **SJ1-42534-SMT-TR** (MartinLaza's pick from revision 2). Footprint `UpBox:Jack_2.5mm_SameSky_SJ1-4253x_Horizontal`; #2/#3 measured at ±4.0 on the p2 drawing (§1 had ±3.9 scaled). J3 at (72.9, 1.3); the Ambient block fits right of the jack and under its tail without growing; D1903 moved 2.2 mm right and the D1901/D1902 pair 0.5 mm, so the back-panel light pipes (#41) move with them. The Same Sky 3D model is a manual download like the others (`hw/lib/UpBox.3dshapes/models.toml`).

| Connector | Options | Cost / box | Layout impact | Sourcing | Recommendation |
|---|---|---|---|---|---|
| **Ambient Sensor (J3)** | (a) keep PJ-242 · (b) **SJ1-42534-SMT-TR** · (c) SJ2-25414D-SMT-TR | (b) +$1.29 · (c) +$1.31. Fee unchanged | (b) new land pattern 11.5 mm over the pads. **J3 to x ≈ 72.9 (J11), Ambient block about 3 mm right into 5.5 mm.** Escapes re-routed · (c) nearly today's grid, block stays | (a) 1.8k at JLC, pinout unverified (#19) · (b) 60 at JLC, **53k at Digi-Key** · (c) 96 at JLC, 866 at Digi-Key | **(b), if the Ambient block fits in 5.5 × 11 mm** after the placement pass. Otherwise (c). Either closes #19 with a published pin table and gives 1 A |
| **Dew Probes (J4/J5)** | (a) keep PJ-320D · (b) **MJ1-3510-SMT-TR** · (c) SJ2-35364B-SMT-TR | (b) +$1.43 (JLC list) · (c) +$3.85. Fee unchanged | (b) plate holes unchanged. Tip pad on +x: **J4's clamp runs into the H2 keep-out**. J5 shifts about 7 mm right · (c) same J4 problem, plate holes 0.4 mm lower | (a) 72k at JLC · (b) **0 at JLC**, 2.7k at Digi-Key · (c) 100 at JLC, 0 at Digi-Key | **(b) electrically and mechanically**, but only after deciding H2 (#98) and the JLC route (consigned / global / DNP). Until then keep (a) for v1 |
| **Dew Channels (J9/J10)** | (a) AV-5 only · (b) **AV-5 primary + RCJ-04x as the alternative on one footprint** · (c) RCJ-01x | (b) 0 | (b) rear drill 1.0 × 2.6 at 8.4. Axis and plate holes unchanged · (c) new footprint and plate holes | (a) 3.1k at JLC · (b) + RCJ-041 22 at JLC, 12.6k at Digi-Key · (c) 196 at JLC | **(b).** Same body, a one-drill change, and a Digi-Key-buyable second source. No rating gain: #30's accepted risk stays |

### Open questions for MartinLaza

1. **Ambient:** go with SJ1-42534, accepting J3 at x ≈ 72.9 and a placement pass for the Ambient block? Or SJ2-25414D if the block doesn't fit?
2. **Dew Probe, #38:** is "no ring contacts" (mono jack) acceptable in place of "rings grounded"?
3. **Dew Probe, J4:** move H2 (#98), keep the PJ-320D on J4 only (+1 unique part), or accept a longer tip trace before the clamp (breaks DP-L1)?
4. **Dew Probe, sourcing:** MJ1-3510 has 0 at JLC. Consigned, global sourcing, or DNP and hand-soldered?
5. **Dew Channel:** adopt the shared footprint and RCJ-04x as the alternative? If so, which colour (JLC holds black RCJ-041 and white RCJ-043)? A sample check of pin fit and joint comes first.
6. **Required current:** does the RCA stay at 1.65 A (#30) or become the 3 A PWM case (#188)? No Same Sky RCA states either.
7. **Ambient panel:** `board.toml` has J3 on the back edge, while `connectors.toml` says front. Which is right?

## 7. Follow-ups found while researching (not acted on)

- `connectors.toml` `AMBIENT.panel = "front"` and CONN-connector-list disagree with J3's placement on the back edge (`board.toml` y 0.3).
- `parts.toml` `rating_src` for C18080, C431535 and C49284719 says "Molex PS-43045 / maker catalogue", which looks like a copy-paste from the Micro-Fit entries.
- The PJ-242 pad-to-contact mapping (#19) stays open if the Ambient jack is kept.

## 8. Sources

- Same Sky SJ1-4253X-SMT datasheet, rev 1.07, 09/12/2024, <https://www.sameskydevices.com/product/resource/sj1-4253x-smt.pdf>
- Same Sky MJ1-3510-SMT-TR datasheet, rev 1.03, 09/12/2024, <https://www.sameskydevices.com/product/resource/mj1-3510-smt.pdf>
- Same Sky RCJ-04 datasheet, rev 1.07, 10/15/2026, <https://www.sameskydevices.com/product/resource/rcj-04.pdf>
- Same Sky RCJ-01 datasheet, 08/12/2026, <https://www.sameskydevices.com/product/resource/rcj-01.pdf>
- Same Sky SJ-252X-SMT, 09/12/2024, <https://www.sameskydevices.com/product/resource/sj-252x-smt.pdf>
- Same Sky SJ2-25414D-SMT-TR, 09/12/2024, <https://www.sameskydevices.com/product/resource/sj2-25414d-smt-tr.pdf>
- Same Sky SJ2-35364B-SMT-TR, rev 1.05, 11/05/2024, <https://www.sameskydevices.com/product/resource/sj2-35364b-smt-tr.pdf>
- Same Sky terms of use, <https://www.sameskydevices.com/terms-of-use>
- BOOMELE AV-5 drawing AVK8 3.662.0005, `hw/datasheets/boomele-av-5-rca-datasheet.pdf`
- JLCPCB parts backend (`selectSmtComponentList`), read 2026-10-30: C4992566, C4991678, C4992860, C4992325, C4992759, C4992825, C18080, C4991888, C4992008, C4991844
- Digi-Key product pages, read 2026-10-30: SJ1-42534-SMT-TR (659908), MJ1-3510-SMT-TR (659909), RCJ-041 (408505), SJ2-25414D-SMT-TR (6619288)
- KiCad 10 `Connector_Molex:Molex_Micro-Fit_3.0_43045-0600_2x03_P3.00mm_Horizontal` (J11 courtyard)
- Repo: `hw/connectors/connectors.toml`, `hw/parts.toml`, `hw/base_unit/board.toml` (`[[part]]`, `[[block]]`, `[[keepout]]`), `hw/base_unit/build.py`, `hw/lib/UpBox.pretty/*`, `docs/layout/dew_probe.md` (DP-L1, DP-L7), `docs/layout/ambient_sensor.md`, `docs/requirements/CONN-connector-list.md`, #38, #188

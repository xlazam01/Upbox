# Front-panel jacks to Same Sky: research

Research for [#194](https://github.com/xlazam01/Upbox/issues/194): replacing the no-name jacks (Ambient Sensor J3, Dew Probes J4/J5, Dew Channels J9/J10) with Same Sky (formerly CUI Devices) parts that a builder can buy from Mouser, Digi-Key or TME and solder by hand. Nothing in the design changes until MartinLaza decides from this note. Any change then goes through the G2 reopen batch (#173).

Researched 2026-10-30. Source tags follow the pcb-layout skill: **[CITED]** means I opened the owning source (the Same Sky datasheet, the JLC/LCSC parts backend, a repo file); **[VERIFY]** means the source was secondary or the drawing is ambiguous, so check it on a sample or with the vendor; **[INFERENCE]** means I derived it, with the working shown. Board coordinates are the `board.toml` frame: back edge y = 0, front edge y = 118.

The Same Sky datasheets are **linked, not stored** in `hw/datasheets/`. Same Sky's terms of use say site content "may not be copied, modified, or reproduced without prior written consent" (sameskydevices.com/terms-of-use, read 2026-10-30).

## 0. Summary

1. **The proposed Ambient part is wrong for the job.** SJ-252x-SMT is a 3-conductor (TRS) jack: sleeve, tip, ring, plus a tip switch on the SJ-2524 [CITED SJ-252X-SMT p2]. The Ambient Sensor needs 4 conductors. The Same Sky part that fits is **SJ2-25414D-SMT-TR**: 2.5 mm, 4 conductors (TRRS), tip and ring-1 switches, 1 A / 12 V dc, JLC C4992008, 96 in stock.
2. **SJ2-35364B-SMT-TR fits the Dew Probes electrically.** It is a 3.5 mm 4-conductor jack with a tip switch, rated 1 A / 12 V dc. A TS or TRS plug grounds ring 1, ring 2 and sleeve, which keeps the #38 decision. On the board, its tip pad comes out on the **other side** of the jack from the PJ-320D's. On J4 that puts the probe clamp inside the H2 standoff keep-out, so Dew Probe 1 has to be re-placed.
3. **RCJ-04x does not remove the borrowed RCA rating.** Its datasheet gives **no rated current or voltage at all**, and its operating range is −25 to **70 °C** [CITED RCJ-04 p1]. The figure `DEW_BASE.rated_src` borrows today (1 A) comes from the RCJ-01 datasheet, which states 1 A / 24 V dc [CITED RCJ-01 p1]. No Same Sky RCA I read states ≥ 1.65 A, so the #30 accepted risk stays whichever part is fitted. JLC holds 22 RCJ-041 (black), which is about two batches.
4. **Fees do not change. Part prices do.** Every swap replaces one Extended part with one Extended part, so the unique-part fee stays at 3 × $3.07 per batch for these jacks. Swapping all three adds about **$8.50 per box** in part prices (§5).
5. **None of the current LCSC parts drops onto the new footprints.** Each needs a new project footprint, and each current part becomes `no_alternative` or stays only after a sample check (§4).

## 1. Ambient Sensor (`AMBIENT`, J3)

**Today:** XUNPU PJ-242, 2.5 mm TRRS, SMD, C49284719 (alt HOOYA PJ-242-X, C19190913). Rated DC 30 V / 0.5 A [CITED hw/datasheets/xunpu-pj-242-datasheet.pdf]. Required 33 mA (`connectors.toml`).

### 1.1 Proposed SJ-252x-SMT: rejected

| Item | Finding | Tag |
|---|---|---|
| Variants | SJ-2523-SMT-TR (no switch), SJ-2524-SMT-TR (tip switch) | [CITED] datasheet p1 part-number key |
| Conductors | **3**: pin 1 sleeve, 2 tip, 3 ring, 4 = NP (2523) or tip switch (2524) | [CITED] p2 pin table and Ø2.5 mating plug drawing (3 contacts) |
| Ratings | 12 V dc, 1 A, 50 mΩ, −25 to 85 °C, 5,000 cycles | [CITED] p1 |
| Sourcing | JLC C4991836 (2523) Extended, 254 in stock, $1.38; C18623825 (2524) Extended, 121, $1.55 | [CITED] JLC parts backend, 2026-10-30 |

It cannot carry AMB_VDD, SDA, SCL and GND. Using it would need a bus change (#38) and is out of scope.

### 1.2 Same Sky part that fits: SJ2-25414D-SMT-TR

Datasheet: <https://www.sameskydevices.com/product/resource/sj2-25414d-smt-tr.pdf> (rev date 09/12/2024).

| Item | Finding | Tag |
|---|---|---|
| MPN | **SJ2-25414D-SMT-TR**: 2.5 mm, right angle, SMT, gold-plated contacts, tape and reel | [CITED] p1–p2 |
| Conductors | 4: pin 1 sleeve, 2 tip, 3 ring 1, 4 ring 2, 10 tip switch, 11 ring-1 switch | [CITED] p2 pin table |
| Ratings | 12 V dc, **1 A**, 30 mΩ, −25 to 85 °C, 5,000 cycles. Against the 33 mA required and the 0.5 A stored today, this is a 2× higher datasheet rating | [CITED] p1 |
| JLC / LCSC | C4992008, **Extended**, 96 in stock, $1.55 (qty 1) | [CITED] JLC parts backend, 2026-10-30 |
| Distributors | Digi-Key 866 in stock, $1.34 (1) / $1.14 (10), Active | [CITED] digikey.com product 6619288, 2026-10-30 |
| Other variants | SJ2-2541x A/B/C, SJ2-2540x, SJ2-2577x are listed at JLC with 0 stock. SJ1-42534-SMT-TR (C4992566, 60 in stock) is rated only 300 mA / 16 V | [CITED] JLC |

**Body and land pattern** [CITED p2 drawing; positions along the axis are from the body face, behind the 0.8 mm nose]:

| | PJ-242 (today) | SJ2-25414D |
|---|---|---|
| Body | 10.6 long + 1.5 nose, 5.0 wide (6.2 over the tabs) | 12.0 long + 0.8 nose, 5.0 wide (6.0 over the tabs), 4.0 tall |
| Pad columns (along the axis) | 1.7 / 5.4 / 9.2 | 1.7 / 5.4 / 9.1 |
| Pad rows (across) | 6.5 over the pads | 7.0 over the pads, 1.5 × 1.5 pads (6) |
| Locating posts | Ø1.5 holes at 2.8 and 7.8 | Ø1.4 holes at 2.8 and 7.8 |

The two grids are almost the same. The PJ-242 looks like a copy of the SJ2-2541x land pattern [INFERENCE]. **The contact on each pad is not the same.** I read the SJ2 drawing as a top view with the mouth to the left, then turned it to J3's orientation (rotation 0, mouth at −y). The result:

| Pad position at J3 | PJ-242 (CONN-connector-list, still unverified, #19) | SJ2-25414D [INFERENCE from p2 drawing] |
|---|---|---|
| front, −x | 1 = sleeve → GND | 4 = ring 2 → AMB_SCL |
| front, +x | 1G = tip → AMB_VDD | 1 = sleeve → GND |
| middle, −x | 5 = ring 1 → AMB_SDA | 2 = tip → AMB_VDD |
| middle, +x | 2 = ring 2 → AMB_SCL | 3 = ring 1 → AMB_SDA |
| rear, −x | 4 = switch | 10 = tip switch, no connect |
| rear, +x | 3 = switch | 11 = ring-1 switch, no connect |

**Footprint and placement** [INFERENCE]:
- J3 stays at (72.375, 0.3). The body runs 1.4 mm deeper into the board (rear at about y 12.3, against 10.9 today). Its courtyard reaches about x 76.2, and the Ambient Sensor block rect starts at x 76, so the block either moves 0.3 mm right or keeps its parts below y 12.5.
- All four signal pads change sides, so the escapes in `docs/layout/ambient_sensor.md` (VDD and SCL in the right column) are re-routed. The block's parts can stay where they are.
- The nose is the same Ø4 class. The cutout size probably stays, but check the axis height on a sample [VERIFY].
- `board.toml` puts J3 on the **back** edge (y 0.3, beside USB-C), while `connectors.toml` and CONN-connector-list say `panel = "front"`. This note follows the board. The mismatch is a follow-up (§7).

**Pin mapping (layout gate #79):** KiCad 10 ships `Connector_Audio:AudioJack4_SwitchTR1`, which matches the tip and ring-1 switches. The footprint pads would be T = 2, R1 = 3, R2 = 4, S = 1, with the switch pads left as no-connects. The `build.py` map becomes `{"2": "AMB_VDD", "3": "AMB_SDA", "4": "AMB_SCL", "1": "GND"}`. This mapping comes from a real manufacturer pin table, so the "verify on a sample" note on PJ-242 (#19) would go.

**Alternatives:** PJ-242 and PJ-242-X cannot be `alternative` on the SJ2 footprint unless a sample shows the contacts match the SJ2 pad by pad. Per the table above they probably don't. Record `no_alternative = "no stocked LCSC TRRS 2.5 mm part shares the SJ2-2541x pinout"` until a sample says otherwise [VERIFY].

## 2. Dew Probes 1-2 (`DEW_PROBE_BASE`, J4/J5)

**Today:** SHOU HAN PJ-320D, 3.5 mm 4-pole SMD, C431535 (alt PJ-342, C668606), KiCad footprint `Connector_Audio:Jack_3.5mm_PJ320D_Horizontal`. Rated 1 A (JLC listing). Required 0.33 mA (#38).

Datasheet: <https://www.sameskydevices.com/product/resource/sj2-35364b-smt-tr.pdf> (rev 1.05, 11/05/2024).

| Item | Finding | Tag |
|---|---|---|
| MPN | **SJ2-35364B-SMT-TR**: 3.5 mm, right angle, SMT, silver-plated, tape and reel (600/reel). There is only one variant, no suffix to choose | [CITED] p1–p3 |
| Conductors | 4: pin 1 sleeve, 2 tip, 3 ring 1, 4 ring 2, 10 tip switch. Mating plug 14 mm (the standard 3.5 mm length) | [CITED] p2 |
| TS / TRS plug | A TS plug's sleeve spans the sleeve and both ring contacts, and a TRS plug's ring lands on ring 1. With pins 1, 3 and 4 on GND, every plug grounds everything except the tip. **This keeps the #38 decision** | [INFERENCE] from the p2 contact order (1, 4, 3, 2 from the mouth) |
| Tip switch (10) | Touches the tip contact with no plug in. Left unconnected, an empty jack reads as an open NTC, the same as today | [INFERENCE] |
| Ratings | 12 V dc, **1 A**, 50 mΩ, −25 to 85 °C, 5,000 cycles. Same 1 A as stored today, and now from a datasheet rather than a JLC listing | [CITED] p1 |
| JLC / LCSC | C4991888, **Extended**, 100 in stock, $2.36 (1) / $1.98 (10) | [CITED] JLC backend and LCSC API, 2026-10-30 |
| Distributors | Digi-Key Active, $1.32 (1) / $1.12 (10), **no stock shown, 9-week lead time**. Arrow: 0 stock, 1,800 minimum | [CITED] Digi-Key search page; Arrow [VERIFY, secondary snippet] |

**Body and land pattern** [CITED p2]: body 12.0 long + 2.0 nose (Ø5.5), 6.0 wide, 4.3 tall. Five SMD pads 2.0 (along the axis) × 2.9 (across), in two rows with their centres 4.5 mm either side of the axis. Pads 4, 3 and 10 are in one row, pads 1 and 2 in the other, at about 1.9 / 5.2 / 11.5 mm behind the body face. Two Ø1.1 locating holes on the axis, 1.9 and 6.5 mm behind the face [VERIFY: which reference line the 11.50 dimension uses].

| | PJ-320D (today) | SJ2-35364B |
|---|---|---|
| Length incl. nose | 14.8 | 14.0 |
| Over the pads, across | 9.0 (pads ±3.25, 2.5 long) | 11.9 (pads ±4.5, 2.9 long) |
| Tip pad | rear, −x side at J4 (board x 23.5) | rear, **+x** side at J4 (axis + 4.5 = x 31.2) [INFERENCE: drawing turned 90° CCW so the mouth points to +y] |

**Footprint and placement** [INFERENCE from `board.toml`]:
- Keep the nose tip where #185 put it, in line with the Micro-Fit body faces at y ≈ 119.45. The body then spans y ≈ 105.45–117.45, which is 0.8 mm shorter at the rear than today.
- The pads reach x 20.8–32.7 at J4 and 50.0–61.9 at J5. That clears J9 (courtyard to x ≈ 17.4) and J10 (from x ≈ 36.1).
- **J4: the tip pad moves to x ≈ 31.2.** The Dew Probe placement puts UESD.1 at the tip pad (DP-L1: clamp first), and that spot is inside the **H2 standoff keep-out [27, 95.5, 34, 102.5]**. Dew_Probe_1's rect [20, 92, 34, 104] would have to move, or H2 would have to move. H2 is `locked = false` (#98), but it is the Extension's standoff, so moving it touches #98/#185.
- **J5:** the tip pad moves to x ≈ 60.4. That is still inside Dew_Probe_2's rect [50, 94, 62, 104], but next to Stepper Channel 2's rect at x 62. The block's `at` moves about 8 mm right (from the tip pad at x 52.7).
- The front cutouts (#96): the axis is about 2.1 mm above the board against 2.5 mm today, and the nose is Ø5.5. The plate holes drop about 0.4 mm [VERIFY: the 2.10 dimension reads as the axis height].

**Pin mapping (#79):** use KiCad 10's `Connector_Audio:AudioJack4_SwitchT1`, with pads named by the datasheet: T = 2 → PROBEn, R1 = 3 → GND, R2 = 4 → GND, S = 1 → GND, switch 10 not connected. KiCad has no Same Sky SJ2-3536x footprint, so the footprint is a project one in `hw/lib`. Same Sky's own "PCB Footprint" download could be the starting point if its licence allows.

**Alternatives:** PJ-320D and PJ-342 do not fit this land pattern (different pad rows and holes). Record `no_alternative` [INFERENCE].

## 3. Dew Channels 1-2 (`DEW_BASE`, J9/J10)

**Today:** BOOMELE AV-5, RCA, right angle, THT, C18080, no alternative. `rated_a = 1.0` borrowed from the CUI RCJ-01 datasheet. `required_a = 1.65` (#30, 1.5 A × 1.1 trip), with an accepted risk. PO-10's "3 A PWM" is the switch's thermal case (REQ-PO), not a connector requirement. #188 asks whether it should become one.

Datasheet: <https://www.sameskydevices.com/product/resource/rcj-04.pdf> (rev 1.07, 10/15/2026, "updated drawing").

| Item | Finding | Tag |
|---|---|---|
| MPN | **RCJ-04x**, through hole, right angle, 2 contacts. Colour suffix: 1 black, 2 red, 3 white, 4 yellow, 5 blue, 6 green, 7 orange | [CITED] p1 |
| Ratings | **No rated current, no rated voltage.** Contact resistance ≤ 30 mΩ, 500 V ac withstand, **−25 to 70 °C**, 5,000 cycles | [CITED] p1 spec table |
| Against required | Neither the 1.65 A in `connectors.toml` nor the 1 A stored today is backed by this datasheet. At 1.65 A and 30 mΩ, each contact dissipates about 82 mW [INFERENCE]. 70 °C leaves about 19 K above the 50.5 °C inside air (PB-08) for self-heating plus the strap's heat [INFERENCE] | |
| JLC / LCSC | RCJ-041 (black) C4992759 **22**; RCJ-043 (white) C4992825 6; RCJ-042/044/045/046/047 at 0. All Extended. RCJ-041 is $1.86 (1) / $1.81 (10) | [CITED] JLC backend, 2026-10-30 |
| Distributors | RCJ-041: Digi-Key 12,626 in stock, $2.07 (1) / $1.76 (10), Active | [CITED] digikey.com product 408505 |

**RCJ-01x, for comparison** (the series `rated_src` cites; <https://www.sameskydevices.com/product/resource/rcj-01.pdf>, 08/12/2026): **24 V dc, 1 A**, −40 to 85 °C, 1,500 cycles [CITED p1]. JLC has RCJ-014 (yellow) C4991844 with 196 in stock at $1.69, plus RCJ-012 (27), RCJ-011 (21) and RCJ-017 (22) [CITED]. Its body differs: 11.0 wide (11.6 over the shell legs), 12.0 tall, axis 6.6, three Ø2.6 shell holes 5.0 apart in a row and the centre pin Ø1.7 4.5 mm behind [CITED p2]. I did not do the placement check for RCJ-01x. It is in this note only because it is the one Same Sky RCA with a stated rating.

**RCJ-04 body and land pattern** [CITED p2; VERIFY slot orientation]: body 10 wide × 10 deep × 13 tall, barrel Ø8.3 × 9.4 long, axis **6.5** mm above the board. Terminal 1 is 4.0 mm behind the body face and terminal 2 is 8.5 mm behind, both oval slots. Two board-lock tabs sit 1.7 mm behind the face, 10.3 mm apart.

| | AV-5 (today, `hw/lib`) | RCJ-04 |
|---|---|---|
| Body | 10 wide, ≈ 10.1 deep | 10 wide, 10 deep |
| Centre pin | 8.3 mm behind the face (pad 1) | 8.5 mm (terminal 2) |
| Shell pin | 4.4 mm behind the face (pad 2) | 4.0 mm (terminal 1) |
| Extra holes | — | 2 board-lock tabs at ±5.15, 1.7 mm behind the face |
| Axis above the board | 8.0 (`[[counterpart]]`) | 6.5 |

**Which terminal is which** [INFERENCE, VERIFY on a sample]: terminal 1 is nickel-plated brass and terminal 2 is tin-plated brass. The barrel in the photo is nickel. The side view shows the ground spring at 4.0 mm and the centre-pin tail at 8.5 mm. So **terminal 1 = shell (GND), terminal 2 = centre (OUT)**, the reverse of the AV-5 footprint's pad numbers. Number the new footprint's pads after the `Conn_Coaxial` symbol (1 = centre, 2 = shield) and note the datasheet numbers in its description. Then the `build.py` map `{"1": OUT, "2": GND}` stays as it is.

**Footprint and placement** [INFERENCE from `board.toml`]:
- J9 stays at x 12.15 and J10 at x 41.327, with the body face flush with the front edge. The centre pin moves to y 109.5, 0.2 mm further in, so PO4/PO5's OUT pour still covers it. The shell pin moves to y 114.0, 0.4 mm further out, so the GND pour reaches a little further.
- The board-lock tabs at x 7.0 / 17.3 (J9) and 36.2 / 46.5 (J10), y 116.3, need small GND or unconnected holes in the front strip. They are close to the J4 and J5 pad rows (x 20.8 and 50.0) but clear.
- **End plate (#96):** the RCA holes drop 1.5 mm (axis 6.5 against 8.0). The barrel is Ø8.3.
- **#188 Micro-Fit beside each RCA:** the RCJ-04 body has the AV-5's width, so the room for a second footprint is the same. The board-lock tabs at ±5.15 sit where an overlapping Micro-Fit courtyard would go, so settle the tab holes in the same layout pass as #188.

**Alternatives:** AV-5's pins are 3.9 mm apart against 4.5 mm, and it has no tab holes. It does not fit the RCJ-04 land pattern, so keep `no_alternative`. RCJ-041 to 047 differ only in housing colour [CITED p1], so the other colours can be the alternative, although JLC has stock of only two of them.

## 4. Footprints and alternatives at a glance

| Connector | New footprint | Today's part as `alternative`? | KiCad symbol |
|---|---|---|---|
| Ambient (SJ2-25414D) | project, from the p2 land pattern | No, unless a PJ-242 sample matches the SJ2 contacts pad by pad [VERIFY] | `AudioJack4_SwitchTR1` |
| Dew Probe (SJ2-35364B) | project, from the p2 land pattern | No: different pad rows and holes | `AudioJack4_SwitchT1` |
| Dew Channel (RCJ-04x) | project, from the p2 land pattern | No: 3.9 mm vs 4.5 mm pitch, no tab holes. Another RCJ-04 colour can be | `Conn_Coaxial` (unchanged) |

The Extension Module uses the same RCA and PJ-320D parts (CONN-connector-list). A swap on the Base Unit should carry over to it when the Extension comes back into scope.

## 5. Cost

Fee rule: $3.07 per unique Extended part per order batch. Batch = 5 boxes. Prices are JLC at qty 10 where shown, otherwise qty 1 [CITED JLC, 2026-10-30].

| Connector | Qty/box | Today $/pc | Same Sky $/pc | Δ parts $/box | Δ unique Extended | Δ fee $/box |
|---|---|---|---|---|---|---|
| Ambient | 1 | 0.244 | 1.55 (SJ2-25414D) | +1.31 | 0 (one replaces one) | 0 |
| Dew Probe | 2 | 0.054 | 1.98 (SJ2-35364B) | +3.85 | 0 | 0 |
| Dew Channel | 2 | 0.136 | 1.81 (RCJ-041) | +3.35 | 0 | 0 |
| **All three** | | | | **≈ +8.51** | 0 | 0 |

Stock per batch: 10 RCA, 10 probe jacks, 1 × 5 ambient. JLC covers about two batches of RCJ-041 (22), ten of SJ2-35364B (100) and nineteen of SJ2-25414D (96). Past that the routes are:
- **JLC global sourcing or a consigned part**, so JLC still fits it. I did not check the fees or lead time [VERIFY].
- **DNP, hand-soldered by the builder.** The RCJ-04 is THT and easy. On the 2.5 mm jack the SJ2 pads reach 1.0 mm past the body, and on the 3.5 mm one they lie wholly outside it, so a fine iron reaches them [INFERENCE]. The Dew Probe has no Digi-Key stock today (9-week lead).

## 6. Decision table

| Connector | Options | Cost / box | Layout impact | Sourcing risk | Recommendation |
|---|---|---|---|---|---|
| **Ambient Sensor (J3)** | (a) keep PJ-242 · (b) **SJ2-25414D-SMT-TR** (the proposed SJ-252x is TRS and does not work) | (b) +$1.31, fee unchanged | (b) new footprint on nearly the same grid. All 4 signal pads change sides, so re-route the Ambient block escapes. Body 1.4 mm deeper | (a) 1.8k at JLC, pinout unverified (#19) · (b) 96 at JLC, 866 at Digi-Key | **Switch to (b).** It needs 4 conductors, and SJ2-25414D brings a published pin table (closes the #19 sample check), 1 A, and local stock. PJ-242 becomes `no_alternative` unless a sample matches |
| **Dew Probes (J4/J5)** | (a) keep PJ-320D · (b) **SJ2-35364B-SMT-TR** | (b) +$3.85, fee unchanged | (b) pads 3 mm wider across. Tip pad on the +x side: **Dew_Probe_1 runs into the H2 keep-out**, so move the block or H2. Dew_Probe_2 shifts about 8 mm right. Cutout about 0.4 mm lower | (a) 72k at JLC · (b) 100 at JLC, **no Digi-Key stock, 9 weeks** | **Keep (a) for v1** unless local buying matters more than re-placing J4 next to H2. If you switch, decide the H2 move first |
| **Dew Channels (J9/J10)** | (a) keep AV-5 · (b) RCJ-04x · (c) RCJ-01x (rated 1 A, not placed) | (b) +$3.35, (c) ≈ +$3.1. Fee unchanged | (b) pins within 0.4 mm of today, plus 2 tab holes. **Plate holes drop 1.5 mm.** Tabs interact with #188 · (c) different body and 4 holes, not checked | (a) 2.7–3.1k at JLC · (b) 22 RCJ-041 at JLC, 12.6k at Digi-Key · (c) 196 RCJ-014 at JLC | **Don't switch to RCJ-04x.** It states no current rating and tops out at 70 °C, so it removes nothing from the #30 risk. If you want Same Sky here, evaluate RCJ-01x instead: rated 1 A / 24 V, so `rated_src` becomes its own part's datasheet. The 1.65 A accepted risk stays either way |

### Open questions for MartinLaza

1. **Ambient:** accept SJ2-25414D-SMT-TR in place of the proposed SJ-252x (which is TRS)?
2. **Dew Probe:** is local buying worth re-placing Dew Probe 1 around H2 (or moving H2, #98)? Or keep the PJ-320D for v1?
3. **Dew Channel:** keep AV-5, or have RCJ-01x checked (footprint, plate cutout, #188)? If an RCA changes, which housing colour? JLC holds black RCJ-041 (22) and yellow RCJ-014 (196).
4. **Required current:** does the RCA requirement stay at 1.65 A (#30), or become the 3 A PWM case of PO-10 that #188 raises? No Same Sky RCA states either.
5. **Out of stock at JLC:** consigned or global-sourced parts, or DNP and hand-soldered by the builder?
6. **Ambient panel:** `board.toml` has J3 on the back edge, while `connectors.toml` says front. Which is right?

## 7. Follow-ups found while researching (not acted on)

- `connectors.toml` `AMBIENT.panel = "front"` and CONN-connector-list disagree with J3's placement on the back edge (`board.toml` y 0.3).
- `parts.toml` `rating_src` for C18080, C431535 and C49284719 says "Molex PS-43045 / maker catalogue", which looks like a copy-paste from the Micro-Fit entries.
- The PJ-242 pad-to-contact mapping (#19) stays open if the Ambient jack is kept.

## 8. Sources

- Same Sky SJ-252X-SMT datasheet, 09/12/2024, <https://www.sameskydevices.com/product/resource/sj-252x-smt.pdf>
- Same Sky SJ2-25414D-SMT-TR datasheet, 09/12/2024, <https://www.sameskydevices.com/product/resource/sj2-25414d-smt-tr.pdf>
- Same Sky SJ2-35364B-SMT-TR datasheet, rev 1.05, 11/05/2024, <https://www.sameskydevices.com/product/resource/sj2-35364b-smt-tr.pdf>
- Same Sky RCJ-04 datasheet, rev 1.07, 10/15/2026, <https://www.sameskydevices.com/product/resource/rcj-04.pdf>
- Same Sky RCJ-01 datasheet, 08/12/2026, <https://www.sameskydevices.com/product/resource/rcj-01.pdf>
- Same Sky terms of use, <https://www.sameskydevices.com/terms-of-use>
- JLCPCB parts backend (`selectSmtComponentList`) and LCSC product API, read 2026-10-30: C4991836, C18623825, C4992008, C4991888, C4992759, C4992825, C4991844, C18080, C431535, C49284719
- Digi-Key product pages: RCJ-041 (408505), SJ2-25414D-SMT-TR (6619288), search for SJ2-35364B-SMT-TR, read 2026-10-30
- Repo: `hw/connectors/connectors.toml`, `hw/parts.toml`, `hw/base_unit/board.toml` (`[[part]]`, `[[block]]`, `[[keepout]]`, `[[counterpart]]`), `hw/base_unit/build.py`, `hw/lib/UpBox.pretty/*`, `hw/datasheets/xunpu-pj-242-datasheet.pdf`, KiCad 10 `Connector_Audio` library, `docs/requirements/CONN-connector-list.md`, REQ-PO PO-10, #188

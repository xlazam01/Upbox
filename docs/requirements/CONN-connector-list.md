# CONN: v1 connector list

Status: **REVIEW** (schematic frozen at G2 #128, 2026-10-28) · Owner: MartinLaza · Created 2026-10-25 · Issue #30

Every connector on the Base Unit and the Extension Module, so the panel layout and the G3 mechanical freeze have a fixed input. Terms follow [`GLOSSARY.md`](../../GLOSSARY.md). The data, with its sources, is in [`hw/connectors/connectors.toml`](../../hw/connectors/connectors.toml). `hw/connectors/test_connectors.py` checks it in CI (job `schematic-rules`).

| ID | Requirement | Check |
|---|---|---|
| CONN-01 | Each contact SHALL carry its highest sustained current at no more than **80 %** of its rated current. | CI |
| CONN-02 | Each connector SHALL name its board part with an LCSC number, its JLCPCB class and stock, and the cable-side part. | CI (fields) |
| CONN-03 | A Power Output, input or Dew Channel connector's rating SHALL come from a manufacturer datasheet, not a distributor listing. | HR |

CONN-01 follows the 80 % used for semiconductors in SCH-ELE-01, which does not cover connectors yet. Molex's own figures already assume a 30 °C temperature rise, so 80 % of them is conservative.

## Base Unit

Panels are 1.6 mm FR4 end plates on the 1455L1201 (#41).

| Connector | Panel | Qty | Board part (LCSC, class, stock) | Alternative | Cable side | Rated / required per contact |
|---|---|---|---|---|---|---|
| 12 V input | back | 1 | Amass XT60PW-M (C98732, Ext, 13.0k) | none found | XT60H-F, 12 AWG | 30 A / 16 A |
| Host Output (5 A Power Output) | back | 1 | Molex 43045-0200, Micro-Fit 2×1 RA (C122431, Ext, 15.2k) | CJT C3030WR-2x1P (C239459) | 43025-0200 + 43030-0007, **20 AWG** | 7 A / 5.5 A |
| 3 A Power Outputs | back | 2 | Molex 43045-0200 (C122431) | C239459 | 43025-0200 + 43030-0007 | 7 A / 3.3 A |
| Stepper Channels 1-2 | back | 2 | Molex 43045-0600, Micro-Fit 2×3 RA (C127367, Ext, 33.5k) | CJT C3030WR-2x3P (C239461) | 43025-0600 + 43030-0007, 22-24 AWG | 4.5 A / 1.5 A |
| USB-C | back | 1 | Hroparts TYPE-C-31-M-12 (C165948, Ext, 324k) | TYPE-C-31-M-12A (C5337088) | standard USB-C cable | 5 A / 0.5 A |
| Dew Channels 1-2 | front | 2 | RCA jack RA, Same Sky RCJ-041 (C4992759, Ext, 22); or a Micro-Fit 2×1 (C122431) on the overlapping footprint, one per channel (#188) | RCJ-043 (C4992825) | RCA plug on the strap (or Micro-Fit 2×1) | ~1 A / 1.65 A (accepted) |
| Dew Probes 1-2 | front | 2 | Same Sky MJ1-3510-SMT-TR 3.5 mm mono (C4992325, Ext, 0 at JLC; Digi-Key 2.7k), stereo SJ1-351x land pattern (#194) | SJ1-3515-SMT-TR stereo (C22359767, 397) | 3.5 mm TS/TRS plug on the probe | 1 A / 0.3 mA |
| Ambient Sensor | front | 1 | Same Sky SJ1-42534-SMT-TR 2.5 mm TRRS, no switch (C4992566, Ext, 60; Digi-Key 53k) | SJ1-42535TS-SMT-TR (C4991678), same land pattern | TRRS cable to the probe head | 1 A / 33 mA |
| Flat Panel Port | front | 1 | Molex 43045-0400, Micro-Fit 2×2 RA (C122413, Ext, 5.5k) | CJT C3030WR-2x2P (C5362472) | 43025-0400 + 43030-0007 | 5.5 A / 3.2 A peak (pin 2: servo stall 3.0 A + LED 0.16 A; ADR 0013) |
| Fan Output | inside, front | 1 | JST PH B4B-PH-K-S, 1×4 2.0 mm vertical (C131334, Ext, 175.7k) | HCTL WAFER-PH2.0-4PZZ (C5359601) | PHR-4 + SPH-002T-P0.5S on the shortened fan cable | 2 A / 0.62 A |
| Board-to-board link | inside | 1 | HanElectricity 2541FV-2x20P-B socket (C25503128, Ext, 4.7k) | none verified (#40) | — | 3 A / 2.2 A |

## Extension Module

Panels are part of the printed belly (ADR 0006).

| Connector | Qty | Board part (LCSC, class, stock) | Alternative | Cable side | Rated / required per contact |
|---|---|---|---|---|---|
| 6 A Power Output | 1 | Amass XT30PW-F (C2913282, Ext, 46.1k) | XT30PW-F30.G.Y (C30170176) | XT30U-M, 16-18 AWG | 15 A / 6.6 A |
| Dew Channels 3-4 | 2 | RCA jack RA, AV-5 (C18080) | none found | RCA plug on the strap | ~1 A / 1.65 A (accepted) |
| Dew Probes 3-4 | 2 | PJ-320D (C431535) | PJ-342 (C668606) | 3.5 mm plug | 1 A / 0.3 mA |
| Stepper Channel 3 | 1 | Molex 43045-0600 (C127367) | C239461 | 43025-0600 + 43030-0007 | 4.5 A / 1.5 A |
| Board-to-board link | 1 | Hong Cheng HC-PZ254-12.5L-2x20PZ (C42163093, Ext, 760) | none verified (#40) | — | 3 A / 2.2 A |

Stock and class were read on 2026-10-25 from the JLCPCB parts backend. Board-side power connectors are male where a powered cable plugs in (input) and female or shrouded where the box supplies power (outputs). The Micro-Fit header pins are shrouded.

**Fees:** every connector is Extended. That is 10 unique Extended parts on the Base Unit with the fan header (about $6.00 per box at 5 boxes) and 5 on the Extension Module (about $3.00), on top of the part prices. The PJ-320D, PJ-242 and link fees are already counted in the #38 and #40 costs.

## Pinouts

The Flat Panel Port pinout is ADR 0013's (it replaced ADR 0004's on #236). The XT60, Power Output, Stepper Channel and Dew Channel pinouts were approved by MartinLaza on 2026-10-26 (PR #76). The Base Unit root (`hw/base_unit/build.py`) uses them:

| Connector | Pinout |
|---|---|
| 12 V input, XT60PW-M | 1 = −, 2 = + (footprint pads 1 and 2; as the footprint's silkscreen and the + moulded on the part. Corrected on 2026-11-29, review 1.1: it was drawn 1 = +) |
| Power Outputs, Micro-Fit 2×1 | 1 = switched 12 V, 2 = GND |
| Stepper Channels, Micro-Fit 2×3 | 1 = GND, 2 = B2, 3 = A2, 4 = HOME, 5 = B1, 6 = A1: each coil pair in one column (2/5, 3/6). It's the pinout of the earlier UpBox boards (Upbox, UpboxAddon, UpboxCompactV2), so motor cables carry over (MartinLaza, 2026-10-30, #198; replaces PR #76's 1 = A1 … 6 = GND) |
| Dew Channels, RCA | centre = switched 12 V, shell = GND |
| Dew Probes, MJ1-3510 / SJ1-351x | tip = probe, sleeve = GND; on a stereo jack ring = GND (#38); switch pads not connected. Mono preferred (#194) |
| Ambient Sensor, SJ1-42534 | T = #2 tip (AMB_VDD), R1 = #3 ring 1 (AMB_SDA), R2 = both #4 ring 2 (AMB_SCL), S = #1 sleeve (GND); switch pads #5/#6 unconnected. From Same Sky's pin table (SJ1-4253X-SMT rev 1.07 p2), so #19 closes. Probe cable wire colours (MartinLaza's probe, bring-up 2026-12-22), tip to sleeve: white (3.3 V), yellow (SDA), red (SCL), black (GND) |
| Flat Panel, Micro-Fit 2×2 | 1 = GND, 2 = +12 V (servo and LED anode), 3 = LED− (into the sink), 4 = servo bus (ADR 0013) |
| Fan Output, JST PH 1×4 | 1 = GND, 2 = +12 V, 3 = tach, 4 = PWM (PC fan pinout, decided on #83, 2026-10-26) |
| Board-to-board link | `fw/pinmap/board_pins.toml`; its `+12V_EXT` block is `+12V_IN` on the Base Unit |

The RCA (RCJ-04), 3.5 mm (SJ1-351x) and 2.5 mm (SJ1-4253x) footprints are project footprints drawn from their datasheets (`hw/lib/UpBox.pretty`). Check them against the drawings before fab.

## Dew strap guidance (for the user documentation)

- A Dew Channel takes a strap that draws **at most 1.5 A when fully on**. Firmware switches the channel off above 1.65 A for 2 s, or above 2.25 A for 10 ms, and reports why.
- Check the strap against the highest input voltage, not 12 V: current = input voltage / strap resistance. At up to 15 V, the strap needs **at least 10 Ω**, which is about 14 W at 12 V. A strap labelled "12 V, 18 W" (8 Ω) draws 1.9 A at 15 V and trips.
- The limit is the full-on current, not the average: firmware judges the current only during the PWM on-time (#33). Lowering the duty cycle does not make a bigger strap acceptable.
- Use a well-fitting RCA plug and keep the contacts clean. A loose or oxidised RCA contact heats up at currents near its rating.
- In automatic mode the box cannot notice a Dew Probe that has fallen off the optic: it then heats up to the highest level, `dew.n.max`. Set that no higher than the optic and the strap can bear all night (MartinLaza, 2026-12-24, #344: "Accept all ten").
- For a heater above 1.5 A, use two smaller straps on two Dew Channels, or power it from a Power Output (on/off only, no PWM).

## Output port guidance (for the user documentation)

Decided 2026-10-28 on #148 (REQ-PO PO-15).

- The Host Output (5 A) and the 3 A Power Outputs are general 12 V ports for any device: a mini PC, a USB hub, a cooled camera, a rotator, a filter wheel or a focuser. Each port promises its rated current and protects itself against a short or an overload.
- On a short or an overload the port switches off and stays off, and the app reports a fault. Nothing is damaged. Remove the cause, then switch the port on again.
- **Large devices may not start.** A device with large input capacitors and no inrush limiting of its own can trip the port when it is switched on. Mini PCs on a short, thick cable are the most likely. Devices up to about 150 µF of input capacitance always start. Most devices built for a wall adapter start too, especially on a longer or thinner cable. If a device trips the port every time it is switched on, power it from its own adapter, or use a device with soft-start.
- The Host Output comes on with the box. If the Host does not start, the box is still running: check the fault in the app.

## Sources

- Micro-Fit 3.0: [Molex PS-43045 rev N](../../hw/datasheets/molex-ps-43045-micro-fit-dual-row.pdf) (2016), sheet 2, section 4.2, derating table (reference values, 30 °C rise, all circuits powered). It covers 20–30 AWG crimps. Agency rating 5 A per circuit (section 4.1).
- XT30PW / XT60PW: the Amass catalogue that LCSC hosts for C431092: p8 XT30PW-F 15 A rated, 30 A peak; p10 XT60PW-M 30 A rated, 60 A peak; −20 to 120 °C. It is not stored in the repo (18 MB).
- RCA: no stocked LCSC RCA PCB jack states a current rating above 200 mA. The CUI RCJ-01 series datasheet gives 1 A, which is typical for RCA jacks.
- Others: JLCPCB listings (ratings far above the need).

## Open points

1. **Host Output (decided 2026-10-25, renamed 2026-10-27):** rated **5 A**. It was the camera output; since #125 it powers the Host, because a 3 A output cannot run a thin client, and the camera moves to a 3 A Power Output. Firmware defaults per #33: slow trip 5.5 A for 2 s, fast trip 7.5 A for 10 ms. 5.5 A sits just under 80 % of the Micro-Fit's 7 A (5.6 A), and only with **20 AWG** wire, so the user documentation must call for 20 AWG on the Host cable. The Extension Module's 6 A Power Output keeps its XT30. The Host Output is on at power-up and starts a Host with up to **2.2 mF** of input capacitance (#124, REQ-IP IP-06). The user documentation states this limit; a Host with more may stop the box from starting. Whether the Host Output itself turns on into that capacitance depends on the device and its cable (accepted risk, #148): see the output port guidance.
2. **Dew Channels on RCA (accepted risk, decided 2026-10-25):** RCA stays (the astronomy convention for dew straps, #10). The Dew Channels are rated **1.5 A**, down from 3 A, with firmware defaults per #33: fast trip 2.25 A for 10 ms, slow trip 1.65 A for 2 s. The 1.65 A sustained current is above the roughly 1 A typical RCA rating, and that risk is accepted with the strap guidance below. The CI check records it as `accepted_risk` instead of failing.
3. **No second source** for the XT60PW-M, the RCA jack or either link part. The link alternatives are noted on #40 as unverified.
4. **Fit check** against the samples from #19 when they arrive: panel cutouts, plug clearances, the 2×20 stack height.
5. **Amass datasheet** not stored (18 MB). If SCH-CAL-03 applies to connector ratings, store an extract or the smaller Amass sheets.

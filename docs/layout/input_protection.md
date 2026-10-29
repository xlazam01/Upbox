# Input Protection: layout constraints

`[placement.input_protection]` in `hw/base_unit/board.toml`. Audited in #168 against the `pcb-layout` rules and the datasheets below.

**Status values:**
- **check:** a `--check` row enforces it.
- **ok:** measured on the board and fine.
- **review:** goes to the #120 human gate or to routing (#118/#119).
- **deviation:** the layout differs from the rule, with the reason given (approved by MartinLaza on PR #171, 2026-10-29).

## Documents

| Part | Role | Document | Layout guidance |
|---|---|---|---|
| LM74800-Q1 | URP | TI SNOSD95C (LM7480-Q1), Dec 2020, §12 | Yes: §12.1 list, Fig. 12-1 common drain |
| LM5069-2 | UHS | TI SNVS452G, Jan 2020, §11 | Yes: §11.1.1, Fig. 46 Kelvin, Fig. 47 quiet ground |
| INA226 | UMON | TI SBOS547C, Aug 2026, §8.4 | Yes: §8.4.1, Fig. 8-4 |
| IRFS7430TRL7PP | QRP, QOV | Infineon datasheet (`hw/datasheets`) | None in the datasheet; generic rules apply |
| IPB017N10N5LF | QHS | Infineon datasheet | None; generic rules apply |
| SMCJ20CA / SMCJ16A | DTVSIN, DTVS | Vishay SMCJ datasheet | None; PW-12 applies |
| HoCG2512 2.5 mΩ | RSHUNT | Milliohm datasheet | None; Kelvin rules from the LM5069 and INA226 apply |
| RVT 470 µF | CBULK | DMBJ RVT series | None; GP-10 applies |

## Constraints

| ID | Tier | Constraint (source) | Status |
|---|---|---|---|
| IP-1 | T1 | LM7480: A, DGATE and C close to the QRP source, gate and drain; HGATE and OUT close to the QOV gate and source; DGATE to the gate "with short trace" (§12.1) | deviation D4: DGATE → QRP.1 13.4 mm, HGATE → QOV.1 19.3 mm, A → QRP.2 14.2 mm, OUT → QOV.2 18.8 mm |
| IP-2 | T1 | LM7480: CVS close to VS and chip GND (§12.1) | check: `near` CVS.1 → URP.10 ≤ 5 mm (4.51) |
| IP-3 | T2 | LM7480: CCAP across CAP–VS away from the MOSFET, so heat doesn't change its value (§12.1) | ok: CCAP is 2.1 mm from the QRP courtyard. The datasheet is characterised with 0.1 µF and CCAP is 470 nF X7R (±15 % to 125 °C), so a hot CCAP still has ≥ 4× that |
| IP-4 | T1 | LM7480: transient suppression close to the LM7480 (§12.1); PW-12: TVS directly at the connector | deviation D1 |
| IP-5 | T1 | LM5069: VIN bypass close to RSNS, not at the VIN pin, or the trace from RSNS to VIN plus the cap form an LC filter in a hot short (§11.1.1, Fig. 43) | **fixed in #168:** CHS moved from beside UHS (10.0 mm from RSHUNT.1) into the gap between the QOV and QHS columns; check `near` CHS.1 → RSHUNT.1 ≤ 4.5 mm (3.74) |
| IP-6 | T0 | LM5069: Kelvin sense; SENSE to the FET-side pad, VIN to the input-side pad (Fig. 46) | check: UHS.1 → RSHUNT.2 ≤ 8 (5.62), UHS.2 → RSHUNT.1 ≤ 14 (11.37); review: Kelvin traces from the pad inner edges, routed as a pair (#119) |
| IP-7 | T1 | LM5069 close to the input connector (§11.1.1) | deviation D2 |
| IP-8 | T1 | LM5069: component grounds joined at the GND pin, then to system ground at one point (§11.1.1, Fig. 47) | deviation D3 |
| IP-9 | T2 | LM5069: heat sinking for Q1 (§11.1.1) | ok: QHS drain zones on L1, L3, L4 (≥ 600 mm², #80 rule 4); the per-part check is #112 |
| IP-10 | T1 | LM5069: input and return paths parallel and close (§11.1.1) | ok: L2 is a solid GND plane under the whole spine |
| IP-11 | T0 | INA226: IN+ and IN− Kelvin to the shunt pads (§8.4.1) | **fixed in #168:** the IN+ check pointed at pin 8 (VBUS). **#177:** UMON turned 90° so pins 10 and 9 face the shunt: UMON.10 → RSHUNT.1 ≤ 4.5 (3.63), UMON.9 → RSHUNT.2 ≤ 5 (4.61). Review: separate traces from VBUS (#119) |
| IP-12 | T1 | INA226: VS bypass as close as possible to VS and GND (§8.4.1) | check: CMON.1 → UMON.6 ≤ 3 (1.80) |
| IP-13 | T1 | PW-13: connector → TVS → reverse-polarity FET → bulk → load | ok: J1 → DTVSIN/CIN → QRP → QOV → RSHUNT → QHS → CBULK |
| IP-14 | T2 | GP-10: electrolytic ≥ 4 mm from hot parts (natural convection) | ok: CBULK courtyard is 6.3 mm from QRP and 6.0 mm from QHS |
| IP-15 | T1 | CUR-01…08: copper for 11.5–15 A, and vias per amp where the current changes layer | check: five `[[spine]]` sections with IPC-2221 floors (#111, #115); `ends` at the QRP, QOV and QHS sources, RSHUNT.1 and CBULK + hold every layer change to ≤ 1 A a via (31 transfer vias added after #171) |
| IP-16 | T1 | GP-05/GP-06: a sensitive high-impedance node stays short and out of the power area | **#177:** QLATCH (its drain is the LM5069 UVLO node, 15k/5.1k divider) moved from between CBULK and QHS to the UHS row: check QLATCH.3 → UHS.3 ≤ 4 (3.24; was 23.2). RLATCH beside it |
| IP-17 | T1 | PW-12: TVS decoupling at the TVS | **#177:** CCATH moved from the DTVS anode side to under its cathode: check CCATH.1 → DTVS.1 ≤ 5 (4.25; was 8.7) |
| IP-18 | T1 | GP-25, §4.2: support parts at their pins, facing them; divider and timing nodes short | **#177:** LM74800 OV/SW ladder regrouped under pins 4–5 (OV node 7.5 → 1.75 mm), CVS under VS (4.5 → 2.9 mm). RPWR and RPGD moved to the LM5069's right-side pins 7–8 (4.8 → 1.6, 5.0 → 1.9 mm), the OVLO pair under pin 4 (4.8 → 2.1 mm), CTIMER and CMON turned to face their pins. Every passive on an IC pin has a `near` row, which `--check` also holds to facing |

## Deviations

Approved by MartinLaza on PR #171, 2026-10-29 (IP D4: option A).

- **D1: DTVSIN is 19.6 mm from the J1 VIN_RAW pin and about 25 mm from URP (IP-4).**
  - **Why:** J1's VIN_RAW pin is the outer one, 3 mm from the board edge, and the input path runs past H3 down the edge. An SMC TVS fits only in the rect beside J1.
  - **Why that's acceptable:** the TVS sits on the VIN_RAW spine pour, about 18 mm wide on L1 with L2 GND 0.2 mm below. That is roughly μ0·h·l/w ≈ 0.5 nH, plus the vias, so about 2 nH in all [INFERENCE]. PW-12's failing example had 52 nH.
- **D2: UHS is about 50 mm from J1 (IP-7).** The ideal diode and OV cut-off come first (REQ-IP), so the hot-swap stage can't be at the connector. The input inductance is the spine's, and PB-09 sizes the bulk for a hard short.
- **D3: no separate quiet ground island (IP-8).** Each part gets its own via into the solid L2 GND plane (#80). A split island goes against GP-03 and CU-20 (one continuous plane), and the plane under the block carries no switching current.

- **D4: the LM74800 gate traces are 13–19 mm long (IP-1).** The approved #115 arrangement puts the QRP and QOV tabs face to face, so their leads point opposite ways. URP, sitting at the drain junction, can't be close to both gates. The options:
  - **(A) Keep it. Recommended.** Route DGATE and HGATE as short, direct tracks over L2 GND, each with its return beside it. 13–19 mm is about 10–15 nH [INFERENCE]. The datasheet asks for short traces but gives no length or inductance limit.
  - **(B) Move URP to the QRP lead end.** DGATE becomes about 5 mm, but HGATE about 30 mm.
  - **(C) Put both FETs' leads on the same side.** This undoes the #115 drain spine, which was approved.

## Review at #120

- Kelvin pairs IP-6 and IP-11 are routed from the inner pad edges and don't share copper with the 12 V pour.
- The DGATE and HGATE traces are direct, over L2 GND, as D4 decides (IP-1).

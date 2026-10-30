# Logic Power: layout constraints

`[placement.logic_power]` in `hw/base_unit/board.toml`. Audited in #168. Status values as in [input_protection.md](input_protection.md).

## Documents

| Part | Role | Document | Layout guidance |
|---|---|---|---|
| TPS560430X | UBUCK | TI SLVSE22B, Jun 2018, §11 | Yes: §11.1–11.1.2, Fig. 27 |
| USBLC6-2SC6 | UESD | ST Doc ID 11265 Rev 5 | Yes: Fig. 18 only (flow-through D+/D−, 100 nF CBUS at VBUS) |
| MHCC10040-150M | LBUCK | Chilisin datasheet | None; PW-16 (closed core) is met by the molded part |
| AO3401A, M7, MF-NSMF050 | QUSB, DTAP, FUSB | Datasheets in `hw/datasheets` | None; generic rules apply |

## Constraints

| ID | Tier | Constraint (source) | Status |
|---|---|---|---|
| LP-1 | T1 | CIN as close as possible to VIN and GND; local top-side GND for the input and output caps to the GND pin (§11.1 item 1; PW-03, PW-08) | check: CIN2.1 → U.5 ≤ 3 (2.18), CIN1.1 → U.5 ≤ 5 (4.81); input loop CIN2 → VIN → GND → CIN2 is 2.95 mm² between pad centres. CIN2.2 is 4.3 mm from GND pin 2, on the far side of the SOT-23. Review: Fig. 27 joins them with top GND copper under the package and vias; #119 or a block `copper` zone |
| LP-2 | T1 | CB cap across CB–SW, short (Fig. 27; PW-06) | check: CBOOT ≤ 2.5 mm to pins 1 and 6 (1.68, 1.68) |
| LP-3 | T1 | SW to the inductor short and just wide enough (§11.1.1; PW-21, PW-31) | check: LBUCK.1 → U.6 ≤ 5.5 (4.82) |
| LP-4 | T1 | Output caps close to the inductor's VOUT end and closely grounded to the GND pin (§11.1.1) | **added in #168:** check COUT.1 → LBUCK.2 ≤ 5 (4.43). Deviation D1 for the ground |
| LP-5 | T1 | FB divider at the FB pin; the VOUT sense trace away from SW and the inductor, ideally on another layer with GND between (§11.1.2; PW-32, PW-33) | check: RFBB.1 → U.3 ≤ 4 (3.44). Review: route the VOUT → RFBT trace on L4 under L2, not under LBUCK (#119) |
| LP-6 | T2 | GND, VIN and SW copper as heat paths, vias to the inner GND plane (§11.1 item 5) | review: fan-out gives the GND pins their L2 vias; the #112 thermal check decides whether the buck needs more |
| LP-7 | T1 | USB ESD as close as possible to the connector, in the path connector → ESD → MCU (USB-01, USB-02, Fig. 18) | ok: UESD.1 is 3.2 mm from the nearest J2 D+ pad, connector-side pins 1/3, MCU-side pins 4/6 |
| LP-8 | T1 | 100 nF CBUS at the USBLC6 VBUS pin (Fig. 18) | **#172:** check CVBUS.1 → UESD.5 ≤ 2.0 (1.66), facing. CVBUS (C306) takes RCC1's old slot beside pin 5, on the VBUS line to RVB1 and F2; its GND pad has 2 vias. RCC1 moved to the free row under the USBLC6 |
| LP-9 | T1 | Shield to GND through RC (USB-03) | ok: RSH and CSH at the receptacle |
| LP-10 | T2 | GP-25: support parts face their pins | **#177:** CIN1 and RFBB turned 180° (RFBB 3.44 → 2.62 mm), new checks for RFBT at FB (1.77), RVB1 at the ESD VBUS pin (2.76). RQG moved under QUSB and turned (6.1 → 3.28 mm to the gate), DQG one row down |

## Deviations

Approved by MartinLaza on PR #171, 2026-10-29 (IP D4: option A).

- **D1: COUT's GND is 18.8 mm from the buck's GND pin (LP-4).** The 15 µH inductor (#152) sits between the buck and the strip right of J14 that takes COUT (#115 deviation 2). COUT's return goes through its own via into the solid L2 plane under the inductor. In a buck the output side carries the smooth inductor current, so it isn't the hot loop (PW-01).

## Schematic findings (the schematic is frozen, G2)

- **S1 (closed by #172):** no capacitor on VBUS_CONN. The USBLC6 layout figure shows 100 nF CBUS at VBUS, which also gives the clamp's Zener a low-impedance reference. Added as CVBUS (C306, C1525) and checked under LP-8.

# Prototype assembly plan: Base Unit v1

The board arrives from JLC with the Basic and Preferred parts and J2 fitted ([README](README.md)). Every other part
is soldered by hand in the order below. **Solder one stage, run its test in [test-plan.md](test-plan.md), and only
then go on.** Stage numbers match the `stage` column of [`bom-split.csv`](bom-split.csv).

On a new board, every hand-solder IC is missing, and no connector except USB (J2) is fitted on this prototype. That missing part is the isolation point for its
block, so the board does not need jumpers for the early stages. Where an already-fitted part ties two blocks
together, it is listed under [Isolation findings](#isolation-findings).

## Tools and materials

| Tool | Used for |
|---|---|
| Temperature-controlled iron, 0.8–1.2 mm chisel and 2.4 mm+ chisel or a 100 W+ iron | Fine pitch / D²PAK-7 tabs, XT60, Micro-Fit |
| Hot-air station, 3–5 mm nozzle | QFN, WQFN, VQFN-HR, WSON, DFN, the TSDSO-14 exposed pads |
| **Bottom preheater (hot plate), 120–150 °C** | Everything on the 4-layer 12 V and GND pours: Q201/Q202/Q204, U1101–U1501, U1601/U1701, R201/R217, C207, L301, and the J1 / J6 power leads. Without it the pours sink the heat and the joints come out cold |
| Leaded paste Sn63Pb37 or SAC305 in a syringe, fine needle (0.25–0.4 mm) | Pads under exposed-pad parts and for QFNs |
| Flux gel (no-clean), wick 1.5 and 2.5 mm, IPA, brush | Drag soldering, bridge removal, cleaning (**not near U2101**, see S4) |
| Microscope or 10× loupe | Every fine-pitch joint before power |
| Kapton tape | Masking U2101 and the plastic jacks during hot-air work nearby |
| Multimeter with continuity/diode, 4-wire or mΩ meter | Pre-power checks, shunt checks |

**Pre-power checks, every stage**, before any supply is connected:
1. Look at the new joints under magnification for bridges and lifted pins, and check pin 1.
2. Measure resistance from each rail the stage touches to GND: VIN_RAW, +12V_TAP, +12V_IN, +3V3, VMOT, FP_12V,
   FAN_VP. Write the values in the stage table. A rail below about 100 Ω, unless the test plan expects that, means
   stop and find the short.
3. Clean the flux off the new joints with IPA (except at S4), then let it dry.

## Package notes

| Package | Parts | How |
|---|---|---|
| WSON-12 3 × 3, 0.5 mm, EP 1.3 × 2.5 | U201 LM74800-Q1 | Thin paste on the EP (about 50 % coverage, a cross), paste beads on the pads. Hot air with the preheater. Check the side fillets for bridges, then wick. The EP is GND |
| MSOP-10, 0.5 mm | U202 LM5069-2, U203 INA226 | Tack two corners, then drag solder with flux. No exposed pad |
| D²PAK-7 (TO-263-7) | Q201, Q204 IRFS7430, Q202 IPB017N10N5LF | Preheater on. Tin the tab pad. Place the part, reflow the tab with hot air or a big chisel tip until the part settles, then do the leads with the iron. The tab (pin 4) is the drain. **Q201 and Q204 share their drains** (back-to-back), with their sources on VIN_RAW and +12V_TAP. Q202's tab is the shunt-side drain and its source pins are +12V_IN |
| 2512 shunt | R201, R217 | Preheater on, big tip, plenty of solder. Both are 5 mΩ: a cold joint shows up directly as a current-reading error |
| SOT-23-5/6 | U302, U301/U401/U501/U601, U903, U1003 | Iron. **Pin 1 orientation** against the silkscreen dot before reflowing the second side |
| LQFP-64, 0.5 mm | U801 STM32G0B1 | Tack opposite corners, check alignment on all four sides, drag solder with flux, wick the bridges. Check every pin for continuity to its pad trace under the microscope |
| VQFN-HR-10 2 × 2, 0.5 mm, HotRod (large IN/OUT pads, no separate EP) | U701, U902, U1801 TPS259470A | The hardest part on the board. Paste a thin bead on each pad, align by eye with the part's markings, hot air with the preheater. Check that the part self-centred. No pin can be reached afterwards, so check IN–OUT and OUT–GND resistance before power |
| TSDSO-14 with EP (PG-TSDSO-14-22) | U1101–U1501 BTS7008-1EPP | The EP is VS = +12V_IN on a large pour: paste on the EP, preheater, hot air. Then touch the leads with the iron. Do one, test it, then the other four |
| VQFN-28 5 × 5, EP with thermal vias | U1601, U1701 TMC2209 | Paste on the EP in a window pattern: the vias wick solder away, so use a bit more than on a plain EP. Preheater and hot air. Check for side bridges. The EP is GND |
| WQFN-24 4 × 4, 0.5 mm, EP | U1901 TCA6416A | Thin paste on the EP, hot air. Check the corner pins |
| DFN-4 1.5 × 1.5, no central pad | U2101 SHT40 | Last on the board area. Little paste and low air flow. **No IPA or flux cleaner on it, and keep solvent fumes away** (Sensirion handling note). The filter-less AD1F has an open sensor port, so keep flux off the top |
| 3225-4P crystal | Y801 | Hot air or iron on the edge castellations. Pins 1/3 are the crystal, 2/4 GND |
| SOD-882 (0402 size) | D904, D1003, D1602, D1702 PESD24VS1UL | Iron, like an 0402. Bidirectional, no polarity |
| SMC | D201 SMCJ16A, D202 SMCJ20CA | Preheater, big tip |
| Bench leads in connector pads | J1, J6–J13, J15, J16 (connectors not fitted) | See [Bench leads](#bench-leads-instead-of-connectors). The power pads sit on pours: preheater and a big tip |

## Polarity checks

| Part | Check |
|---|---|
| J1 input leads | **J1 pad 2 is VIN_RAW (+), pad 1 is GND.** Use a red lead on pad 2 and black on pad 1, and check pad 2 to TP201 with the meter before the first power-up. Final review 1.1 (the XT60 "+" moulding against the footprint) stays open for the next build, which fits the connector |
| D201 SMCJ16A | Unidirectional: cathode band to +12V_TAP. D202 SMCJ20CA is bidirectional |
| C207 470 µF, C1601/C1614/C1701/C1714 100 µF | Electrolytic: the stripe is −, to GND |
| Q201 / Q204 / Q202 | The tab is pin 4, the drain. Q201 sources (pins 2, 3, 5–7) are VIN_RAW, Q204 sources are +12V_TAP, Q202 sources are +12V_IN. The D²PAK only fits one way, so the check is that the gate lead (pin 1) is soldered and not bridged to pin 2 |
| U201, U202, U203, U302, all SOT-23-5/6, U801, U1101–U1501, U1601/U1701, U1901, U2001, U2101, U701/U902/U1801 | Pin 1 against the silkscreen, under the microscope, before reflowing the second side |
| JLC-fitted diodes and LEDs (D301, D302, D902, D1801, D1101–D1501, D1601, D1701, D1802, D1901–D1903) | Check on arrival: the JLC preview is the main check, but a reversed one at S2 or S5 is cheaper to find before power |

## Solder order

### S1 Input protection: J1 leads, D202, D201, U201, Q201, Q204, R201, R217, U202, Q202, C207

Fit: **J1 input leads, D202, D201, U201, Q201, Q204, R201, R217, U202, Q202, C207**.

Leave out:
- **U203 INA226** until S4. It runs from +3V3 and is only readable with firmware. Its pads are on +12V_TAP and
  are harmless while it is unfitted.
- **F301**, so the logic buck has no 12 V feed.
- All BTS7008, eFuses and the stepper/flat-panel/fan parts, so +12V_IN has no load except C207 and the JLC-fitted
  passives.

Isolation: +12V_IN ends at the empty U1101–U1501, U701, U902, U1801 and J14 pads. +12V_TAP ends at the empty F301
pad.

### S2 Logic power: U302, L301, F302, U301, then F301

Fit: **U302, L301, F302, U301** (USB ESD). JLC fitted Q301, D301, D302 and J2.

1. First run the buck from **USB only**, with F301 still out.
2. Then fit **F301** to feed it from 12 V through R301 and D301.

The MCU and the I²C parts are still missing, so the only load on +3V3 is the JLC-fitted pull-ups, LEDs and
dividers.

Isolation: F301 (12 V feed) and F302 (USB feed) are the two isolation points of this block. +3V3 itself has no
series element to any load except L801/L802 at the MCU (see findings).

### S3 MCU: U801, Y801, SWD leads

Fit: **U801, Y801**, and three SWD leads in the J15 pads. JLC fitted R802 (REXT 0 Ω), C806/C807 4.7 pF, L801/L802.

- **R802** is the series point for the crystal drive. It can be replaced by up to about 1.6 kΩ if S3 measures
  drive above 80 µW.
- **L801/L802** isolate the MCU supply from +3V3. They are ferrites, so they can be lifted to power the MCU from
  a separate supply for current measurement.

### S4 I²C devices and input monitor: U1901, U2101, U203

Fit: **U1901 TCA6416A, U2101 SHT40, U203 INA226.** U2001 (EEPROM) came from JLC.

- Fit U2101 last, with Kapton around it, and do not clean it with IPA.
- Isolation: none at the rail. They share +3V3 and I²C2 with the MCU (finding I-3). A bus fault is found by lifting
  parts in the order U2101 → U1901 → U203 → U2001.

### S5 Power outputs: U1201 first, then U1301, U1401, U1501, U1101; output leads J6–J10

1. Fit **U1201 (PO3_1)** first, with leads in the **J7** pads. Test it at S5.
2. Then fit **U1301, U1401, U1501**, with leads in **J8, J9, J10**.
3. Fit **U1101 (Host, J6)** last. **The Host channel switches on as soon as +3V3 is present** (IN_BIAS R1103 to
   +3V3), so its first power-up has no firmware control. Fit it with the J6 leads open and no load.

Isolation: each BTS7008 is its own isolation point (unfitted = channel absent). Fitted, it can be held off by the
IN pull-down (R1x03 4.7 kΩ) for the four non-Host channels. The Host channel has no off state without firmware or
a lifted R1103.

### S6 Stepper supply and drivers: U701, then the TMC2209 channels

1. Fit **U701 TPS259470A** (motor eFuse). Test the VMOT rail with no drivers.
2. Then fit one channel at a time: **U1601, R1601, R1602, C1601, C1614, D1602**, with motor leads in the **J11** pads. Test it, then the same for
   channel 2: **U1701, R1701, R1702, C1701, C1714, D1702**, with leads in **J12**.

The TMC2209 can come from the user's own stock. Isolation: U701 EN (from TCA6416A P00, R704 100 k pull-down) keeps
VMOT off until firmware or a bodge turns it on.

### S7 Fan: U1801, J16 leads

Fit: **U1801 TPS259470A**, with fan leads in the J16 pads. Isolation: U1801 EN (TCA6416A P14, R1804 pull-down).

### S8 Flat Panel / servo / light: U902, U903, Q901, D904, D1003, U1003, Q1004, J13 leads

Fit, in this order:
1. **U902** (eFuse), then test FP_12V alone.
2. **U903, Q901, D904** (servo bus).
3. **U1003, Q1004, D1003** (LED sink).
4. Leads in the **J13** pads.

Isolation:
- U902 EN (P02, R911 pull-down).
- LIGHT_EN (P10, through R1024) gates the sink amplifier.

### S9 Sensors: U401, U501/U601, probe leads

Fit **U401** (ambient probe) and **U501, U601** (dew probes). Solder the probe cables to the J3 / J4 / J5 pads. Isolation: Q401 (JLC-fitted) switches
AMB_VDD and is off by default (R401 pull-up on AMB_PWR_EN_N). The dew probe inputs are passive.

### S10 System

No new parts: the whole board under load (test plan S10). Leave J14 empty unless an Extension is being tested.

## Bench leads instead of connectors

The first prototype has no connectors except USB (J2). Everything else connects through leads soldered into the
connector pads. The pad nets below are read from the hand board.

| Pads | Pad nets | Lead |
|---|---|---|
| J1 (XT60, THT) | 1 GND, **2 VIN_RAW** | 2.5 mm² (AWG 14) silicone, ≤ 30 cm, red on 2 and black on 1. Rated for the 20 A tests in S1. Strain-relieve it to the board with a cable tie through a mounting hole |
| J6 Host (Micro-Fit 2-pin) | 1 OUT_PO6_BASE, 2 GND | 1.0 mm² (AWG 18), 5 A |
| J7, J8 (3 A outputs) | 1 OUT_PO3_1 / OUT_PO3_2, 2 GND | 0.5–0.75 mm² (AWG 20) |
| J9, J10 (dew, RCA footprint) | 1 OUT_DEW1 / OUT_DEW2, 2 GND | 0.5 mm² (AWG 20) |
| J11, J12 (stepper, 6-pin) | 1 GND, 2 OB2, 3 OA2, 4 HOME, 5 OB1, 6 OA1 | 0.5 mm² for the coils; check the motor's pairs with the meter (A1–A2, B1–B2) before connecting. **Never connect or disconnect a motor lead with the driver powered** |
| J13 (Flat Panel 4-pin) | 1 GND, 2 FP_12V, 3 FP_LED_K, 4 FP_SERVO_SIG | 0.5 mm² for 1–2, thin wire for 3–4. Use a 1 m cable to the servo for test 8.5 |
| J16 (fan, JST PH 4) | 1 GND, 2 FAN_VP, 3 TACH, 4 PWM | Thin wire, or the fan's own cable cut and soldered |
| J15 (SWD, JST PH 3) | 1 GND, 2 SWCLK, 3 SWDIO | Three short (≤ 15 cm) thin wires, twisted, to the ST-Link/J-Link. No NRST |
| J3 (ambient, 2.5 mm jack footprint) | T AMB_VDD, R1 AMB_SDA, R2 AMB_SCL, S GND | Solder the probe cable to the pads |
| J4, J5 (dew probes, 3.5 mm jack footprint) | T PROBE1 / PROBE2, R and S GND | Solder the NTC leads, T to the NTC, S to GND |

Because no connectors are fitted, the ESD tests on the jacks and connectors (1.11, 6.12, 8.13, 9.6) wait for the
next build. Their test rows are marked accordingly.

## Isolation findings

The board was not changed. These are notes for the next revision or for the bench.

| # | Finding | Bench workaround |
|---|---|---|
| I-1 | **No test points** on FP_12V, FAN_VP, VBUS, VREF_PROBE or any BTS7008 output. Test points exist only on VIN_RAW, +12V_TAP, +12V_IN, GND, HSWAP_PGD, INA_ALERT (TP201–206), +3V3, GND, CASE (TP301–303) and VMOT, FLT, GND (TP701–703) | Probe at the connector pads and their leads (J13.2 = FP_12V, J16.2 = FAN_VP) or at the output caps |
| I-2 | **The eFuse enables (U701, U902, U1801) come only from the TCA6416A**, so a rail cannot be switched on before S4 and firmware exist | For a bench check before firmware: bodge EN to +3V3 through 1 kΩ (the 100 k pull-down stays), and remove the bodge afterwards |
| I-3 | **+3V3 has no series element** to the IO expander, EEPROM, SHT40, INA226 or the pull-ups; only the MCU has ferrites (L801/L802). A short on one of them loads the whole rail | Fit in the S4 order and measure +3V3 to GND after each part |
| I-4 | **The Host channel (U1101) is on without firmware** as soon as +3V3 is up. There is no jumper to hold it off | Fit it last (S5) with the J6 leads open, or lift R1103 for a firmware-off test |
| I-5 | **The BTS7008 VS pins and the eFuse inputs sit directly on +12V_IN**, with no per-block fuse or 0 Ω. Unfitted parts are the only isolation | Keep to the order above. A failed BTS7008 or eFuse must be removed, not just disabled |
| I-6 | **J14 (board link) connects straight to +12V_IN (pins 1–3) and +3V3 (pin 11)** | Keep it empty on the prototype |
| I-7 | **The DEN line (BTS7008 diagnosis enable) has a 100 k pull-down (R805)**, so no IS current reading is possible without firmware | Bodge DEN (PC6 net) to +3V3 through 10 kΩ for an S5 bench check without firmware |
| I-8 | **The input protection chain has no isolation inside it** (D202 → U201/Q201/Q204 → shunt → U202/Q202). It is soldered and tested as one block | Pre-power resistance checks per pair: VIN_RAW–GND, +12V_TAP–GND, +12V_IN–GND |

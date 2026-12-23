# Prototype bring-up test plan: Base Unit v1

One stage per block, in the solder order of [assembly-plan.md](assembly-plan.md). Do not start a stage until the
one before it has passed. Expected values come from `docs/requirements/REQ-*.md` (IDs given) and the calc
reports (`python hw/calc/<block>.py`). Where a value is derived here and not stated in the repo, it says
"derived".

**Board ID:** ______ **Date:** ______ **Tester:** ______ (one copy of the results tables per board)

## Bench equipment

| Item | Minimum |
|---|---|
| Bench supply | 0–20 V, 0–15 A, CV/CC, with remote sense or short leads. A second 0–30 V / 3 A supply for the reverse and over-voltage tests |
| DMM ×2 | One at ±0.1 % DCV for rail checks. A reference current measurement at ±0.3 % or better (a calibrated shunt + DMM) for INA226 and IS calibration |
| Oscilloscope | 4 channels, ≥ 100 MHz. One active probe or low-capacitance probe (≤ 1 pF) for the crystal. Current probe or a 10 mΩ shunt for inrush |
| Electronic load | 0–15 A at 12 V, CC mode. Power resistors as a fallback: 12 Ω/20 W (1 A), 2.4 Ω/100 W (5 A) |
| Capacitor bank | 2.2 mF / 25 V electrolytic on a Micro-Fit plug, for the Host start test |
| ESD gun | IEC 61000-4-2, ±8 kV contact (S1, S8, S9). If none is available, mark those rows "not run" |
| SWD probe | ST-Link V2/V3 or J-Link, with wires soldered to the J15 pads (1 GND, 2 SWCLK, 3 SWDIO). There is no NRST, so connect without reset ("hot plug") |
| Thermal | Thermocouple or IR camera. SHT40 reference for the box test (S10) |
| Loads | 12 V fan (≤ 0.3 A), NEMA17 steppers ~1 A, STS3215 servo + 1 m cable, 10 kΩ B3950 NTC probes, ambient probe, flat panel (or LED string + 1 Ω), dew heater strips |

**No connectors on the first prototype except USB (J2).** "J1", "J6" and so on below mean the leads soldered to those
pads ([assembly-plan.md](assembly-plan.md#bench-leads-instead-of-connectors)). The ESD rows on connectors and jacks
are marked *next build*.

**General pass rule:** every row in a stage passes, or the deviation is written in the "Notes" column and accepted
by MartinLaza before the next stage.

## Firmware status and what bring-up needs

`fw/` today has only `HAL_Init()` and an empty loop (`fw/src/main.cpp`). There is no console and no driver. The
pin map in `fw/include/upbox_pins.h` and `fw/pinmap/UpBox.ioc` is complete; the .ioc
was re-saved in CubeMX on 2026-12-21 (PC1 SERVO_DE kept, the init list names I2C3).

S1 and S2 need no firmware. From S3 on, a **bring-up firmware** with a USB-CDC text console is needed: it is
[`fw/bringup`](../../fw/bringup/README.md) (flash, magic-packet reflash and the host script are there). Its
command set (`help` on the console gives the exact syntax):

| Command | Does | Stages |
|---|---|---|
| `clk` | HSE → PLL 64 MHz, USB from the PLL. Report the clock source. `mco <div>` puts HSE/div on PA8 (IN_PO3_1 net, free until U1201 is fitted) | S3 |
| `i2c scan` / `i2c rd <bus> <addr> <reg> <n>` / `i2c wr …` | Raw access on I2C2 (internal) and I2C3 (ambient) | S4, S9 |
| `exp out <port> <hex>` / `exp in` | TCA6416A 0x20: P00 STEP_EFUSE_EN, P02 SERVO_EFUSE_EN, P10 LIGHT_EN, P11 AMB_PWR_EN_N, P12/P13 LEDs, P14 FAN_EFUSE_EN; read the FLT inputs P01/P03/P15 | S4, S6–S9 |
| `ina` | INA226 0x40: raw shunt and bus registers, current with a settable cal | S4, S10 |
| `latch <0/1>` | PD0 HSWAP_UVLO_LATCH | S4 |
| `po <ch> on/off`, `den <0/1>`, `is` | BTS7008 IN pins, DEN_BASE (PC6), IS ADC on PB0/PB1/PB2/PC4/PC5, raw and in A (0.101 V/A, derived) | S5 |
| `efuse latch` | On FLT, EN low and held. Needed because the prototype uses TPS259470**A** (auto-retry) | S6–S8 |
| `tmc <n> rd/wr <reg> <val>`, `step <n> <steps> <rate>` | TMC2209 single-wire UART on PD5 (addr 0 / 1). Must clear `GCONF.i_scale_analog` (VREF is grounded) and set IRUN/IHOLD | S6 |
| `fan <duty>`, `tach` | TIM15_CH2 25 kHz on PA3, tach count | S7 |
| `servo ping <id>`, `servo pos <id> <val>` | USART3 on PB8, push-pull half duplex, SERVO_DE on PC1, 1 Mbit/s | S8 |
| `light <mA>`, `vsense` | DAC1 on PA4 **with the buffer off**, clamp 150 mA; PA2 readback. Strobe the UCPD1/2 dead-battery pins first (MC-16) | S8 |
| `adc` | Dew probes, VREF_PROBE, all IS channels, raw codes | S5, S9 |
| `dfu` | Jump to the ROM bootloader | S3 |

**The ROM bootloader can be reached
without firmware:** a blank G0B1 boots into it over USB DFU. That allows the S3 USB check before any code exists.

---

## S0 Bare board on arrival (JLC parts only)

**Preconditions:** board as delivered, nothing soldered by hand.

| # | Test | Expected | Pass | Result | Notes |
|---|---|---|---|---|---|
| 0.1 | Visual: JLC polarised parts (D301, D302, D902, D1801, D1101–D1501, D1601, D1701, D1802, D1901–D1903, Q203, Q301, Q401, Q1801) | Match the silkscreen | all correct | | |
| 0.2 | Resistance to GND: VIN_RAW (TP201), +12V_TAP (TP202), +12V_IN (TP203), +3V3 (TP301), VMOT (TP701) | > 10 kΩ each (only dividers and pull-ups fitted) | > 10 kΩ | | |
| 0.3 | J1 lead polarity: pad 2 to TP201 (VIN_RAW) | 0 Ω; pad 1 to TP204 (GND) 0 Ω. The XT60 moulding check (final review 1.1) waits for the build with connectors | yes; red lead on pad 2 | | |
| 0.4 | Spot-check R204 = 4.7 kΩ, R1x03 = 4.7 kΩ, R1020 = 5.6 kΩ, R802 = 0 Ω (review fixes 2.1, 2.3, 2.4) | values as listed | ±1 % | | |

## S1 Input protection (U201, Q201, Q204, U202, Q202, R201/R217, D201, D202, C207, J1)

**Preconditions:**
- S1 parts fitted; U203, F301 and everything later absent.
- Pre-power resistances logged: VIN_RAW, +12V_TAP and +12V_IN to GND are all > 1 kΩ.

**Bench setup:**
- Supply on J1, CC limit 0.2 A for 1.1–1.6, then raised as listed.
- DMM on TP203 (+12V_IN) to TP204 (GND).
- Scope: CH1 VIN_RAW (TP201), CH2 +12V_TAP (TP202), CH3 +12V_IN (TP203), CH4 HSWAP_PGD (TP205), or a current
  probe for inrush.

| # | Test | Setup | Expected | Pass | Result | Notes |
|---|---|---|---|---|---|---|
| 1.1 | First power, idle draw | 12.0 V, 0.2 A limit | +12V_IN = VIN − (< 0.1 V); input current ≤ 20 mA (IP-12, 3.7 mA calc at 15.5 V) | ≤ 20 mA | | |
| 1.2 | UVLO rising / falling (LM5069) | Ramp 8 → 12 → 8 V slowly, watch TP203 | On 9.69–10.66 V, off 9.51–10.20 V, hysteresis ≥ 0.178 V (IP-03) | in window | | |
| 1.3 | OV cut-off, LM74800 + LM5069 OVLO | Ramp 12 → 17 V slowly, 0.2 A limit | Output stays on at ≤ 14.7 V. It switches off between 14.72 and 16.49 V (LM5069) or 15.17 and 16.71 V (LM74800), whichever comes first, and reconnects from 13.85 V (IP-04). Note which one trips | stays on ≤ 14.7 V; off ≤ 16.71 V | | |
| 1.4 | Reverse polarity | 15.5 V reversed on J1, 3 A limit, 10 s | Input current < 1 mA, +12V_IN = 0 V, no part warm. Re-apply 12 V forward: 1.1 passes again (IP-01, IP-02) | yes | | |
| 1.5 | TVS clamp (optional, with a surge source only) | 1 kV/2 Ω combination pulse or a load-dump simulator, if available | D202 clamps ≤ 32.4 V at VIN_RAW, D201 ≤ 26.0 V at +12V_TAP; nothing fails | as stated | | not required |
| 1.6 | Inrush into C207 | 12 V, 15 A limit, switch the supply on, scope current + TP203 | +12V_IN rises smoothly, inrush is limited by the LM5069 dV/dt; no fault-timer trip (fault time 11.9–42.2 ms, IP-06). Record peak current and rise time | no trip | | |
| 1.7 | Start into 2.2 mF (Host capacitance) | 2.2 mF + 1 A load on +12V_IN (at C207 pads or J14.1–3 with a temporary lead) | Start completes in about 5.5–5.8 ms, under the 11.9 ms minimum fault time (IP-06, PB-09) | starts, no retry | | |
| 1.8 | Current limit / circuit breaker | Electronic load on +12V_IN, ramp 5 → 18 A (12 V, supply limit 20 A); then a 25 A pulse ≤ 5 ms | No trip up to 18 A. Limit 19.8–25.7 A (sense 48.5–61.5 mV across R201‖R217) (IP-05). Record the trip current and the timer | trip ≥ 19.8 A | | |
| 1.9 | Hard short on +12V_IN | Short with 10 mΩ, 20 A supply | LM5069 limits, then the fault timer turns Q202 off. Auto-retry (no MCU, so no latch: R204 holds Q203 off). Q202 stays below 100 °C | protects, no damage | | |
| 1.10 | Voltage drop at 11.5 A (input path heat) | Load 11.5 A for 5 min | Drop J1.1 → TP203 ≤ 0.1 V (0.93 W at 11.5 A, PB). Q201/Q202/Q204 case temperatures logged | ≤ 0.1 V | | |
| 1.11 | *next build:* ESD on J1 (optional) | ±8 kV contact to J1 pins, powered at 12 V | No reset, no latch-up, 1.1 passes afterwards | yes | | |

## S2 Logic power (U302, L301, F302, U301, then F301)

**Preconditions:** S1 passed; S2 parts fitted without F301; +3V3 (TP301) to GND > 1 kΩ.

**Bench setup:**
- A USB-C power source through a USB power meter. Use a PC port or a 5 V supply with a USB-C breakout and 5.1 kΩ
  pull-downs; the board has its own CC pull-downs R303/R304.
- Then the 12 V supply on J1.
- Scope on TP301, 20 MHz bandwidth limit, spring ground tip.

| # | Test | Setup | Expected | Pass | Result | Notes |
|---|---|---|---|---|---|---|
| 2.1 | USB only, no MCU | USB 5 V, F301 out | +3V3 3.223–3.415 V (LP-01); USB current < 20 mA (load is pull-ups, LEDs, dividers) | in window | | |
| 2.2 | Ripple on USB | as 2.1 | Ripple ≤ 2.7 mV typ (LP-12); pass ≤ 30 mV p-p (1 % of rail; no REQ limit for USB) | ≤ 30 mV | | |
| 2.3 | Fit F301; 12 V only | 12 V on J1, USB off | +3V3 3.223–3.415 V; tap current ≈ 0 + buck quiescent | in window | | |
| 2.4 | 12 V ripple, load step | Electronic load 0 → 300 mA → 0 on +3V3 (TP301) | +3V3 stays in 3.223–3.415 V during the step; ripple ≤ 30 mV p-p | in window | | |
| 2.5 | Load capacity | 600 mA on +3V3 | Tap current ≈ 259 mA at 12 V (report); +3V3 in window; U302/L301 < 85 °C | in window | | |
| 2.6 | USB + 12 V together, and hand-over | Both on, then pull 12 V, then pull USB | No +3V3 dip below 3.223 V when either is pulled (D301 / Q301 OR) | no dip | | |
| 2.7 | USB budget | USB only, with the S3+S4 load later (repeat at S4) | ≤ 150 mA (REQ-LP:13, bMaxPower 200 mA) | ≤ 150 mA | | |
| 2.8 | VBUS sense divider | USB 5.0 V | R306/R307 node = 5.0 × 51/(33+51) = 3.04 V (derived) | ±3 % | | |

## S3 MCU (U801, Y801, J15)

**Preconditions:** S2 passed; +3V3 to GND > 500 Ω; U801 every pin inspected.

**Bench setup:**
- USB to a PC; 12 V off for 3.1–3.3.
- SWD probe on J15.
- Low-capacitance probe on the crystal pins.

| # | Test | Setup | Expected | Pass | Result | Notes |
|---|---|---|---|---|---|---|
| 3.1 | Supply current, blank MCU | USB only | +3V3 in window; USB current rises by about 5–20 mA | < 40 mA | | |
| 3.2 | **USB enumeration, blank chip (ROM DFU)** | Plug into PC | Enumerates as "STM32 BOOTLOADER" (`dfu-util -l` or STM32CubeProgrammer USB). Proves D+/D−, U301, the 48 MHz path from HSI48 | enumerates | pass: 0483:df11 "DFU in FS Mode", serial 206B35645830 (2026-12-21) | dfu-util lists `Internal Flash /0x08000000/128*02Kg` (256 kB): check the U801 marking against G0B1RET6 (512 kB) |
| 3.3 | **Bootloader does not cut the input** (review 2.1, IP-08) | 12 V on J1 as well, board in the ROM bootloader | +12V_IN stays on; Q203 gate (R204 node) ≤ 0.55 V | ≤ 0.55 V | | |
| 3.4 | SWD connect | ST-Link/J-Link wired to the J15 pads | IDCODE read, flash erase/program OK | connects | | |
| 3.5 | Flash bring-up firmware, `clk` | — | HSE starts, PLL 64 MHz, USB CDC enumerates on HSE/PLL | runs | pass: SYSCLK 64 MHz from HSE → PLL, USB from PLLQ 48 MHz, CDC enumerates as COM5 (2026-12-21) | HSE ready + PLL lock 189 µs (`clk`) |
| 3.6 | **HSE frequency** | `mco 1` → PA8 (R1203 pad 2, IN_PO3_1; U1201 not fitted yet) | 8 MHz ± 10 ppm part + load error (CL 12.3 pF vs 12 pF, MC-04) → 8.000 MHz ± 200 Hz | ± 25 ppm | | |
| 3.7 | **Crystal drive level** (open point, REQ-MCU:61, MC-04) | Active probe ≤ 1 pF on OSC_OUT (U801 PF1 side, Y801 pin 1 / C806) and on OSC_IN | The calc's full-rail bound is 130 µW at 3.415 V p-p on OSC_OUT (ESR 150 Ω, `hw/calc/mcu.py` drive_level). DL scales with Vpp², so **DL = 130 µW × (Vpp_OSC_OUT / 3.415 V)²**. Pass: DL ≤ 80 µW, i.e. **Vpp_OSC_OUT ≤ 2.68 V** (derived) | ≤ 2.68 V p-p | | |
| 3.8 | If 3.7 fails | Replace R802 0 Ω with 1.0–1.6 kΩ (calc bound 1.6 kΩ), repeat 3.6–3.7 | DL ≤ 80 µW; HSE still starts at cold start (spray or freezer to −20 °C) 10/10 times | starts | | |
| 3.9 | Cold start | Board at −20 °C (freezer), power on 10× | HSE ready every time (gm_crit margin 0.227 of allowed, MC-04) | 10/10 | | |
| 3.10 | USB device on HSE | Bring-up firmware CDC open, 1 MB echo test | No errors | 0 errors | pass: 1 MiB echoed, 0 errors, 118 KiB/s each way (2026-12-21) | `fw/bringup/tools/bup.py COM5 --echo 1048576` |
| 3.11 | DFU entry from firmware | `dfu` | Re-enumerates as STM32 BOOTLOADER; +12V_IN stays on (as 3.3) | yes | pass: re-enumerates as 0483:df11 with the same serial; `:31#` magic packet too (2026-12-21) | +12V_IN not watched during this test (12 V was off) |
| 3.12 | VREF+ | DMM at L802 output (VREF_PROBE) | ≥ 3.21 V (MC-03) | ≥ 3.21 V | | |

## S4 I²C devices: IO expander, EEPROM, SHT40, INA226 (U1901, U2101, U203; U2001 from JLC)

**Preconditions:** S3 passed; +3V3 to GND measured after each part (finding I-3).

| # | Test | Setup | Expected | Pass | Result | Notes |
|---|---|---|---|---|---|---|
| 4.1 | `i2c scan` on I2C2 | USB | ACK at 0x20 (TCA6416A), 0x40 (INA226), 0x44 (SHT40), 0x50 (AT24C256C); nothing at 0x5D (IO-12) | exactly these | pass: 0x20 0x40 0x44 0x50, nothing else; same at 400 kHz (2026-12-21) | I2C3: no device (no Ambient Sensor probe on J3) |
| 4.2 | **I²C rise time** (REQ-IO open point 1, review §5.6) | Scope SCL and SDA at the MCU, 400 kHz | 30–70 % rise ≤ 120 ns (TLA2528 limit, calc 105 ns at 56 pF) and ≤ 300 ns Fast-mode. If > 120 ns: R803/R804 2.2 k → 1.5 k | ≤ 120 ns | pass on SCL (2026-12-22): I2C2 at 400 kHz (≈ 420 kHz measured), INA226 + TCA6416 traffic; FNIRSI DPOX180H, 10× probe, 200 ns/div: 30–70 % rise ≈ 75–80 ns (τ ≈ 85 ns), swing 0 → ≈ 3.1 V, settles within ≈ 0.4 µs. R803/R804 stay 2.2 kΩ | Read from a screen photo (±10 ns). τ / 2.2 kΩ ≈ 38 pF including the probe, against 56 pF in the calc. SDA not measured. A first capture with the probe switched to 1× showed τ ≈ 510 ns (probe cable ≈ 170 pF): measure I²C edges with 10× only |
| 4.3 | EEPROM | Write and read back 32 kB pattern | 0 errors; WP is grounded (write works) | 0 errors | pass: 32768 bytes written (4.96 s) and read back, 0 errors (2026-12-21) |  |
| 4.4 | IO expander outputs | `exp out` each output, DMM at the pin; LEDs D1901–D1903 | Output levels 0 / 3.3 V; LEDs light; at reset all outputs read as inputs (eFuse ENs stay low via their 100 k) | as stated | partial: every output's pin level read back through the input register follows the write; at reset P00/P02/P14 read 0; each eFuse EN on alone with no FLT (2026-12-21) | Step EN: +16 mA at 12 V, both TMC2209 answer (IOIN 0x21 at addresses 0 and 1). LEDs (MartinLaza): green D1901 and the green power LED light but are too bright, red D1902 lights at a reasonable brightness (green 470 Ω KT-0805G vs red 1.5 kΩ KT-0603R). DMM levels not yet recorded |
| 4.5 | IO expander inputs, INT | Pull each FLT input low through 1 kΩ | Read 0; INT (PC2) asserts | yes | | |
| 4.6 | SHT40 internal | Read T/RH | Within ±1 °C / ±5 %RH of a reference beside the board, board unpowered for 10 min before | in tol. | read 24.80 °C / 35.7 %RH (USB only), 25.58 °C / 36.3 %RH (12 V on) (2026-12-21) | no reference meter yet: not judged |
| 4.7 | INA226 bus voltage | 12.0 V on J1 | Bus = DMM at TP202 ± 23 mV (IP-10) | ±23 mV | pass: INA226 12.151 V, DMM 12.15 V at the 12 V test pad (2026-12-21) | zero-load shunt offset −5 to −17 µV (−2 to −7 mA at 2.42 mΩ) |
| 4.8 | **INA226 current vs meter, split shunt** (IP-10, IP open point 15) | Load 0.5, 1, 2, 3, 5, 8, 11, 15 A; reference shunt + DMM ±0.3 % | Effective shunt 2.42 mΩ, R201 share 48.4 % (`copper.json`). Error ≤ 30 mA below 3 A, ≤ 1 % from 3 to 15 A (calc 0.93 % / 27 mA). Record the per-board cal factor | in tol. | partial (2026-12-22): 1 A only, INA226 1.011 A vs bench supply readout 1.00 A (10 mA resolution, not the ±0.3 % reference): +11 mA, inside 30 mA; partial (2026-12-23): INA226 vs bench supply readout 1.150 / 1.160 A, 2.050 / 2.050 A, 3.112 / 3.106 A (+0.2 %), 5.137 / 5.105 A (+0.6 %): in tolerance from 1 to 5 A. 0.5 A point (fan eFuse run, 7.2): 0.500 / 0.513 A (−13 mA), in tolerance. 8, 11 and 15 A open | board idle ≈ 15 mA is in the INA226 reading; 0.5–15 A points with the reference shunt open; 2026-12-23: 10 Ω rheostat on J6, 12.0 V, OWON SPE3103 (readback ≤ 0.1 % + 10 mA per its specification, ≈ 0.3 % at 5 A). The supply is the reference: MartinLaza's multimeter is a Brymen BM257s, 1.2 % + 6 digits on 6.000 A and 1.8 % + 6 digits on 10.00 A (BM250s manual p14), so its reading ≈ 1 % below the supply (3.112 vs 3.07 A and 5.137 vs 5.07 A with ≈ 20 mA board idle added) is inside its own accuracy and does not judge the 1 % limit. No cal factor recorded: the errors are about the size of the supply's uncertainty. No load: INA226 0 to 5 mA against 20 mA on the supply |
| 4.9 | INA226 temperature term | Repeat 4.8 at 5 and 11 A after 15 min at 11.5 A (copper warm); log R201 temp | Shift ≤ −0.0122 %/K × ΔT (REQ-IP:99; review: ≈ −100 ppm/K, 48.87 % at −20 °C → 48.27 % at 100 °C). Record for the firmware correction | record | | |
| 4.10 | Latch | `latch 1` with 12 V on | +12V_IN turns off and stays off; `latch 0` + power cycle restores it (IP-08) | yes | `latch 1`: PGD 0; `latch 0`: PGD back to 1 at once, no power cycle needed (2026-12-21) | matches IP-08 (MCU holds the stage off); this row's "stays off" wording does not. +12V_IN not measured on the DMM during the latch |
| 4.11 | PGD | Read HSWAP_PGD (TP205, PD4) | High with +12V_IN up; VOL ≤ 150 mV when down (IP-09) | yes | high side pass: PGD 3.296 V with +12V_IN up (2026-12-21) | low level (≤ 150 mV, `latch 1`) not yet measured |
| 4.12 | USB budget again | USB only, S3+S4 fitted | ≤ 150 mA (REQ-LP:13) | ≤ 150 mA | | |

## S5 Power outputs (BTS7008 ×5)

**Preconditions:** S4 passed; U1201 + J7 fitted first; 1.1 passes; +12V_IN to GND > 1 kΩ.

**Bench setup:**
- 12 V, 15 A supply on J1.
- Electronic load on the channel's connector.
- Reference current meter in series.
- Scope on the output and the IS line (R1x08 / ADC side).

Repeat 5.1–5.8 per channel. Channel ratings (REQ-PO): Host J6 5 A, PO3_1 J7 3 A, PO3_2 J8 3 A, Dew 1 J9 1.5 A, Dew 2
J10 1.5 A.

| # | Test | Setup | Expected | Pass | Result J6 | J7 | J8 | J9 | J10 | Notes |
|---|---|---|---|---|---|---|---|---|---|---|
| 5.1 | Off state | Channel off (Host: see 5.9) | Output < 0.1 V with a 10 kΩ load; IN ≤ 0.55 V (PO-07) | yes | pass: ≈ 0.03 V | pass: ≈ 0.03 V | pass: ≈ 0.03 V | pass: ≈ 0.03 V | pass: ≈ 0.03 V | 2026-12-22, 12 V on, every channel off by firmware (J6 PA10 low), 10 kΩ on the output, IN at R1x03 pad 2 (MartinLaza: "0.03 roughly everywhere") |
| 5.2 | Switch on/off | `po n on` into 12 Ω | Output = +12V_IN − < 0.1 V; slew 0.16–0.39 V/µs (REQ-PO:15) | in range | pass (2026-12-23) into 12 Ω, 1.015 A: slew 0.28 V/µs on, 0.30 V/µs off; drop ≈ 25 mV. No load: 12.15 V | pass (2026-12-23) into 12 Ω: slew 0.28 V/µs on, 0.29 V/µs off; drop ≈ 26 mV. No load: 12.15 V | pass (2026-12-23) into 12 Ω: slew 0.29 V/µs on, 0.31 V/µs off; drop ≈ 26 mV. No load: 12.15 V | pass (2026-12-23) into 12 Ω: slew 0.27 V/µs on, 0.29 V/µs off; drop ≈ 66 mV through RCA. No load: 12.15 V | pass (2026-12-23) into 12 Ω: slew 0.28 V/µs on, 0.30 V/µs off; drop ≈ 45 mV. No load: 12.15 V | on-state partial (2026-12-21): DMM 12.15 V on every output with all five on, +12V_IN ≈ 12.15 V (INA226 12.147 V), so the drop is below the DMM's 10 mV. Into 12 Ω, ≈ 1.02 A (2026-12-23): `po <channel> on`/`off`, 2 shots each way per channel, scope at 20 µs/div (FNIRSI DPOX180H, 10×), slew over 30–70 %; 10–90 % 42–46 µs on, 37–39 µs off. The scope reads ≈ 6 % low against the DMM, so the slew is × 1.06 (raw 0.26–0.29, also in range). Drop: +12V_IN 11.943–11.947 V (INA226) minus the DMM at the output (MartinLaza): J6 11.92 V, J7 11.92 V, J8 11.92 V, J9 11.88 V, J10 11.90 V; J6's DMM reading is from an earlier run with the same load, the others from the same run. J9 through its RCA connector: ≈ 40 mV more than J6–J8, cause not measured (connector or cable suspected); in proportion ≈ 0.1 V at its 1.5 A rating. Bring-up fw starts J6 (PA10) off |
| 5.3 | IS reading vs meter | `den 1`, load 0.5 A, 1 A, rating; `is` | 0.101 V/A typ (1.5 kΩ / kILIS 14800, derived); kILIS ±4.3 % → ±5 % total incl. 1 % R. 7.95 mA/count (PO-04). Record the per-channel cal | ±5 % (≥ 1 A) | 1 A point: IS 99 mV = 0.980 A vs INA226 1.011 A (−3.1 %); 2026-12-23, IS / supply: 1.118 / 1.140 A (−1.9 %), 2.069 / 2.030 A (+1.9 %), 3.108 / 3.086 A (+0.7 %), 5.099 / 5.085 A (+0.3 %) | 1 A point: IS 97 mV = 0.960 A vs INA226 1.015 A (−5.4 %; −4 % after the ≈ 15 mA idle); 2026-12-23, IS / supply: 1.11–1.12 / 1.157 A (−3.4 to −4.2 %), 2.029 / 2.022 A (+0.3 %), 3.069 / 3.079 A (−0.3 %) | 1 A point: IS 98 mV = 0.970 A vs INA226 1.014 A (−4.3 %); 2026-12-23, IS / supply: 1.13–1.14 / 1.157 A (−1.7 to −2.5 %), 2.02–2.04 / 2.026 A (within 0.7 %), 3.069 / 3.074 A (−0.2 %) | 1 A point: IS 101 mV = 1.000 A vs INA226 1.011 A (−1.1 %); 2026-12-23, IS / supply: 1.168 / 1.152 A (+1.4 %), 1.55–1.57 / 1.528 A (+1.7 to +3 %) | 1 A point: IS 103 mV = 1.019 A vs INA226 1.011 A (+0.7 %); 2026-12-23, IS / supply: 1.198 / 1.160 A (+3.3 %), 1.54–1.57 / 1.52 A (+1.6 to +3.3 %) | partial (2026-12-22): 12 Ω loads on J6 (Micro-Fit) and J9 (RCA), 2 s each; INA226 includes the ≈ 15 mA board idle, bus 11.85 V under load; 0.5 A and rating points and supply readout (MartinLaza) 1.00 A on both, so INA226 +11 mA J7 sits at the −5 % edge: record its per-channel cal (≈ 1.04) and recheck at 3 A.; 2026-12-23: pass from 1 A to the rating on every channel; 0.5 A still open. 10 Ω rheostat, 12.0 V, at least 20 s at the top current, no trips. "Supply" is the SPE3103 readout minus the ≈ 20 mA board idle. Against MartinLaza's multimeter in the load loop (≈ 1 % below the supply): J6 1.127 / 2.0 / 3.05 / 5.05 A, J7 1.14 / 2 / 3.05 A, J8 1.14 / 2.01 / 3.05 A, J9 1.5 A, J10 1.147 / 1.502 A; the largest errors are J10 +4.4 % and +4.8 %, and J9 up to +5 % against a reading given only as 1.5 A; 2026-12-23, product firmware (#322), mA of `:60#` / MartinLaza's multimeter in the load loop, gains `cal.po.n` at 1000, 10 Ω rheostat, 12.0 V: J6 1.125 / 1.129 A (−0.4 %), 5.077 / 5.058 A (+0.4 %); J7 1.108 / 1.138 A (−2.6 %), 3.008 / 3.000 A (+0.3 %); J8 1.109 / 1.128 A (−1.7 %), 3.006 / 3.002 A (+0.1 %). Off: 0 mA (J7, J8). On without load: 1 to 2 mA |
| 5.4 | Full-rating heat | Rating current for 10 min | Case temp logged; no thermal shutdown | no trip | pass (2026-12-23): 5.13 A for 10 min at 12.0 V (supply readout, same at start and end), no thermal shutdown; near U1101 30 °C at ≈ 1 min, 33 °C at ≈ 2.5 min, 34 °C at ≈ 7 min and at the end (MartinLaza, infrared thermometer) | not measured: skipped by MartinLaza's decision (2026-12-23), see Notes | not measured: skipped by MartinLaza's decision (2026-12-23), see Notes | not measured: skipped by MartinLaza's decision (2026-12-23), see Notes | not measured: skipped by MartinLaza's decision (2026-12-23), see Notes | 2026-12-23, J6 only: open bench, board on an insulating pad, 10 Ω rheostat. Surface readings; the room temperature was not noted, so the rise is not known. The closed box is test 10.3. J7–J10 skipped, MartinLaza 2026-12-23: "if 5A didnt cause anything, i assume other outputs perform the same". Same BTS7008 on every channel; switch heat scales with I², so ≈ 36 % of J6's at 3 A and ≈ 9 % at 1.5 A (derived). Each held its rating for at least 20 s without a trip (5.3) |
| 5.5 | Firmware trips | 1.5 × rating for 10 ms → off; 1.1 × rating for 2 s → off (REQ-PO) | Off within the time ±20 % | yes | | | | | | |
| 5.6 | Fault read | Short the output (5 mΩ) with `den 1` | IS clamps at the zener: IIS(FAULT) 4.4–10 mA, SENSE ≥ 2.14 V above the trip level (PO-05); channel protects, recovers after off/on | yes | | | | | | |
| 5.7 | Capacitive turn-on (REQ-PO open point 6) | `po n on` into 146 µF, then into 470 µF | ≤ 146 µF: no latch. Record peak current, trip/no trip at 470 µF | no latch ≤ 146 µF | | | | | | |
| 5.8 | Bootloader idle | Board in ROM DFU (`dfu`) | Channel stays off (IN ≤ 0.55 V, review 2.3: PB10 pull-up vs R1x03 4.7 k) | off | — | open: no load in DFU | pass: off (2026-12-22) | open: no load in DFU | pass: off (2026-12-22) | ROM DFU via `dfu`: 12 Ω loads on J8 and J10, supply readout 15–16 mA = board idle (MartinLaza), so neither came on; IN pin voltages not measured; J7/J9 need a load (or the IN-pin DMM check) |
| 5.9 | **Host at power-up** (J6, U1101) | Fit last, J6 empty, then with 2.2 mF + 2 A on J6, power on J1 | Host output on as soon as +3V3 is up, without firmware; with 2.2 mF no BTS7008 latch-off (2026-10-28 B1) and no hot-swap trip (1.7) | on, no latch | partial (2026-12-23): started into a resistive 5 A (10 Ω rheostat, slider at ≈ 2.4 Ω) 5 of 5 at 12.0 V (5.13 A), 3 of 3 at 11.5 V (4.92 A), 3 of 3 at 11.0 V (4.71 A), supply readout; no BTS7008 latch-off, no dropout seen | — | — | — | — | 2026-12-23 (#413): J6 switched on by the bring-up firmware over USB before 12 V was applied, so the firmware-less R1103 start is not shown; no 2.2 mF. OWON SPE3103, limit 9 A, 30 cm 1 mm² leads. Current flows ≈ 0.35 s after 12 V appears at the INA226. INA226, PGD and current were polled every ≈ 8 ms for 3–4 s per start, so shorter dips are not excluded (no scope trace). The input reads 11.80 V at 5.13 A |

## S6 Stepper supply and drivers (U701, U1601/U1701)

**Preconditions:** S5 passed. U701 fitted, drivers not fitted. Bring-up firmware with `efuse latch` and `tmc`.

| # | Test | Setup | Expected | Pass | Result | Notes |
|---|---|---|---|---|---|---|
| 6.1 | VMOT off at reset | 12 V on | TP701 (VMOT) < 0.1 V (EN P00 pulled down by R704) | < 0.1 V | pass (2026-12-22): TP701 0 V at reset (MartinLaza: "VMOT is literaly zero n reset") | With both drivers fitted and USB connected (2026-12-23), VMOT sits at ≈ 1.5 V with the eFuse off (DMM, MartinLaza; scope 1.3–1.4 V), with 12 V on or off, and falls to 0 V when USB is unplugged (12 V off). So it comes from the +3V3 side; the TMC2209s are the only parts between +3V3 and VMOT, so a leak through them is the likely path (not in the datasheet, a solder or flux leak not excluded). Whether the 0 V reading was taken before the drivers were fitted is not recorded. Proposal, awaiting MartinLaza: keep < 0.1 V for the rail without drivers and set a separate limit with drivers fitted |
| 6.2 | VMOT on | `exp out` P00 = 1 | VMOT = +12V_IN − ≤ 0.2 V; rise ≤ 0.116 s (ST) | yes | pass (2026-12-23), no motor: rise ≈ 27 ms (full swing; 10–90 % 21.4 and 21.0 ms), drop ≈ 15 mV | `exp out 0 1`, 2 shots, scope on TP701 at 20 ms/div (FNIRSI DPOX180H, 10×); the rise starts from the ≈ 1.3 V of 6.1. Drop: +12V_IN 11.985 V (INA226) minus 11.97 V on the DMM (MartinLaza), two meters, so approximate. FLT stayed high. Earlier (2026-12-21): 12.13 V, no load, drop ≈ 20 mV |
| 6.3 | **eFuse trip (U701)** | Electronic load ramp on VMOT | Trip 3.96–4.84 A (ILM R702‖R703 = 750 Ω); TP702 FLT goes low; with TPS259470**A**, firmware drops EN and the rail stays off (auto-retry suppressed) | in window, stays off | | |
| 6.4 | Fit U1601 channel 1 | ENN high (default pull-up) | VMOT current < 10 mA idle | yes | partial (2026-12-22): VMOT on, both drivers fitted, ENN high: INA226 +≈ 20 mA (−8 → +12 mA) for both drivers plus the eFuse | INA226 offset ±10 mA at this level; per-driver split and the supply-readout delta not taken |
| 6.5 | UART | `tmc 0 rd IFCNT`, `GCONF` | Answers at addr 0 (ch. 1) and addr 1 (ch. 2) | answers | pass (2026-12-22): IOIN 0x21 at addr 0 (ch. 1) and addr 1 (ch. 2); GSTAT reset flag; `tmc 1 init` IFCNT +2, CHOPCONF write accepted | Channel 2 (2026-12-22): `tmc 2 init 17 8` IFCNT +2, CHOPCONF 0x14010053 accepted, GCONF read back 0x1C0. |
| 6.6 | **Current limit 1.1 A** (ST-13) | Clear `i_scale_analog`; IRUN = CS 17, IHOLD ≤ 4 (was 5; MartinLaza 2026-12-23: "Pass, hold 4"); motor ~1 A rated; current probe on one coil | Run current ≤ 1.1 A RMS (calc ≈ 1.08 A at CS 17; **the BRA/BRB 0.127 mm neck adds ≈ 13 mΩ, so the real current reads ~10 % low: expect ≈ 0.98 A RMS**, final review §3); hold ≤ 0.33 A RMS | ≤ 1.1 A RMS | pass (2026-12-23), one coil of channel 1, bare MS17HD6P4200: run 1.023 A RMS at CS 17 (method as 6.7); hold 0.30 A RMS at IHOLD 4. IHOLD 5 gives 0.35 A RMS, over the cap. Earlier (2026-12-22), no current probe: CS 17, IHOLD 5, 16 µsteps, 1000 steps/s on the Esprit focuser, out and back. Scope on R1601 (0.1 Ω sense): stealthChop RMS 47 mV, envelope peak ≈ 90 mV; spreadCycle RMS 70 mV. 12 V input (PSU): 0.9 A stealthChop, 1.35 A spreadCycle; hold at IHOLD 5: 0.30 A (INA226) | the sense resistor carries current only in the on (and fast-decay) phases, so its RMS is a lower bound of the coil current, not a measurement (MartinLaza: "this will be reading error"); the 90 mV peak gives ≤ 0.64 A RMS in stealthChop, below the 0.98 A calc. Run current measured 2026-12-23 with a multimeter in series with one motor wire. Hold: multimeter on DC amps in series with the coil, motor stopped at that coil's peak (MSCURACT 247 of 248), readings by MartinLaza "497ma" (IHOLD 5) and "421" (IHOLD 4), divided by √2; no driver fault. The meter's accuracy is not included. Hold input 0.27 A over idle vs ≈ 0.15 A assumed (6.11, REQ-PB open point 10) |
| 6.7 | Default current | IRUN for 0.8 A | 0.8 A ± 10 % RMS (expect ~0.72 A with the neck) | record | pass (2026-12-23): 0.750 A RMS at IRUN 12 (calc 0.78 A, 0.70 A with the neck) | Multimeter on AC amps in series with one coil (OA2, channel 1; readings by MartinLaza: "750mah", "1.023"), bare MOONS' MS17HD6P4200, spreadCycle, 16 µsteps, 4000 steps/s, so the coil current is 62.5 Hz. IRUN 17: 1.023 A. 35 s each, no driver fault; 12 V input 0.26 A and 0.45 A. One coil only; the meter's AC accuracy is not included |
| 6.8 | **VS ripple at 1.1 A** (REQ-ST open point 3) | Scope across C1601/C1614, 1.1 A, 1 kHz step rate | Record ripple current/voltage; calc 381–550 mA RMS per cap against a 280 mA rating, justified by duty; temperature rise of C1601 ≤ 10 K after 3 min | ≤ 10 K rise | pass, judged by MartinLaza (2026-12-23: "capa is cold to touch call it pass"), at the run's current: 3 min 15 s on channel 1, bare MOONS' MS17HD6P4200 (2 A), spreadCycle, CS 17, 16 µsteps, 1000 steps/s; ≈ 30 °C around C1601/C1614, 36 °C on a thermocouple stuck between them, start ≈ 22 °C. Ripple on C1601 ≈ 50 mV RMS, 0.25–0.41 V p-p with spikes | The thermocouple spot rose ≈ 14 K, the area around the caps ≈ 8 K; no reading on the C1601 can itself, so the pass rests on the touch check. U1601 was warmer to the touch than the caps (MartinLaza: "TMC was warmer to touch"), so it may have heated the thermocouple spot; its temperature was not measured. The coil current was not measured in this run; the same motor and CS 17 gave 1.023 A RMS at 4000 steps/s (6.7), below 1.1 A. The ripple current was not measured (voltage only: FNIRSI DPOX180H, 1×, AC). 12 V input 0.40 A steady, no driver or eFuse fault. Before the run the motor coils were cross-wired: 3 A input and a phase B low-side short flag (s2vsb); clean after rewiring. Earlier run (2026-12-22): same settings on the Esprit focuser, 2 turns out and back, hottest point 37 °C, cool to touch (MartinLaza: "37C was tops"), 12 V input 0.78–1.85 A per sample |
| 6.9 | Driver temperature | 1.1 A, 3 min move | TJ ≤ 100 °C (calc 99 °C at 1.1 A; prewarning acts) – measure case ≤ 90 °C | ≤ 90 °C case | pass (2026-12-23), at the firmware's maximum, CS 17 (1.023 A RMS in 6.6): U1601 case 48 °C at the end of 3 min 15 s, thermocouple on the package, start ≈ 22 °C; no t120, otpw or ot flag, no fault in 630 polls | Bare MS17HD6P4200 on channel 1, spreadCycle, 16 µsteps, 1000 steps/s, board in open air; 12 V input 0.40 A. Readings by MartinLaza, times approximate: 40 °C at 20 s, 43 °C at 50 s, 45 °C at 70 s, 46 °C at 100 s, 47 °C at 140 s, 48 °C at the end, so still rising slowly. The current was ≈ 7 % below 1.1 A and not measured in this run. Earlier (2026-12-22): same settings on the Esprit focuser, 2 turns out and back, U1601 ≤ 37 °C (hottest point on the board), no otpw/ot |
| 6.10 | Home inputs | HOME1/2 open and to GND | Open ≥ 2.4 V (high), closed ≤ 0.4 V | yes | pass, logic only (2026-12-22): HOME2/3 open read 1; HOME1 with MartinLaza's Esprit focuser follows the switch (pressed by hand and by a homing run); HOME2 with the same focuser on channel 2: clicks at 2200 steps in, releases at 2000–2400 steps out (≈ 1/16 turn hysteresis), repeatable | the Esprit switch is normally-closed: released = closed = 0, at home = open = 1. Homing on channel 1: + is inward; 16 microsteps, IRUN 12 (≈ 0.78 A), 800–1600 Hz, moved smoothly; home after ≈ 4.75 turns (fine-focus reduction). DMM levels (≥ 2.4 V / ≤ 0.4 V) not measured. Once during the runs the step eFuse latched off (FLT low), not reproduced in 4 tries; `efuse latch` now reads FLT twice and prints the raw inputs Channel 2: + is inward, 16 microsteps, IRUN 17, 1600 Hz, smooth; 1600 steps at IRUN 17 in spreadCycle drew 1.23 A from 12 V (channel 1: 1.35 A); no eFuse trip. |
| 6.11 | Hold current input | Both steppers holding at 0.33 A | 12 V input current increase ≈ 0.15 A per holding stepper (REQ-PB open point 10) | record | partial (2026-12-22): one stepper at a time, IHOLD 5 (≈ 0.36 A RMS calc), 16 microsteps: channel 1 0.30 A, channel 2 0.30 A on the INA226 (idle 0.011 A), so ≈ 0.29 A per holding stepper; PSU readout 0.29 A with channel 2 holding (agrees with INA226 0.27–0.28 A); both holding at once not measured: only one motor (channel 1 empty, ola/olb set, no current added at IHOLD 5), estimate ≈ 0.58 A for two. 2026-12-23, bare MS17HD6P4200 on channel 1, spreadCycle: 0.078 A at IHOLD 5 and 0.065 A at IHOLD 4 (INA226, idle ≈ 0.012 A), so ≈ 0.07 A and ≈ 0.05 A for the motor | About twice the ≈ 0.15 A assumed in REQ-PB open point 10. Input current scales with (CS+1)²: channel 2 at IHOLD 8 drew 0.63 A. Open-load flags (ola/olb) are set at standstill and clear while moving. |
| 6.12 | *next build:* ESD on J11/J12 (optional) | ±8 kV contact on each pin | No damage, no reset | yes | | |

Repeat 6.4–6.10 for channel 2 after fitting U1701.

## S7 Fan (U1801, J16)

| # | Test | Setup | Expected | Pass | Result | Notes |
|---|---|---|---|---|---|---|
| 7.1 | FAN_VP off at reset | 12 V on | J16 pin 2 < 0.1 V | yes | | |
| 7.1a | FAN_VP on | `exp out 1 0x12` (P14 = 1), no fan | J16 pin 2 = +12V_IN − ≤ 0.2 V (DMM at J16.2 and TP203); FLT (P15) stays high | yes | pass: 12.13 V, drop ≈ 20 mV, FLT high (2026-12-21) | no fan |
| 7.2 | eFuse trip | `exp` P14 = 1, load ramp on J16.2 | Trip 0.45–0.62 A (ILM 6.2 kΩ); FLT (P15) low; firmware holds EN low | in window | pass (2026-12-23): tripped at ≈ 0.55 A (INA226 0.55 A; bench supply readout minus ≈ 20 mA board idle 0.54 A); `efuse latch on` turned EN off and the output stayed off for the 5 s checked | 24 Ω load and the 10 Ω rheostat in series on J16.2–J16.1, slider from 0.35 A to ≈ 0.50 A at 12.0 V, then the supply raised in 0.1 V steps; it tripped at 13.4 V. Held 0.48–0.50 A for ≈ 30 s without a trip. One trip only, room temperature |
| 7.3 | **Fan start current vs trip** (FN-02, ratio 0.997) | Real fan, 10 cold starts at 12 V and at 13.8 V | No trip in 10/10 starts; record start peak (must be < 0.45 A) | 10/10 | partial (2026-12-22): MartinLaza's Arctic P12 Pro PST (120 mm, 4-wire) on J16, `fan 100`: 10 of 10 cold starts at 12 V with no trip (FAN_VP off 10 s, then on; FLT read twice right after turn-on and after 3 s, firmware latch armed); 1650–1740 rpm 3 s after each start; 10 of 10 at 13.75 V (INA226 bus) with no trip, 1800–1980 rpm 3 s after each start | Start peak not measured (needs a current probe or scope; INA226 single 1.1 ms samples swing 0–0.43 A while running, so they are not peaks or averages). The first connection did not run (fan not powered: cable/plug), fixed by MartinLaza |
| 7.4 | PWM | `fan 50`, scope on J16 pin 4 | 25 kHz (21–28 kHz), low ≤ 0.8 V with the fan's pull-up (0.68 V calc) | yes | pass (2026-12-22): scope on J16.4 at `fan 50` (MartinLaza, FNIRSI DPOX180H 10×): 25 kHz, 50 % duty, low 0.6 V (≤ 0.8 V, calc 0.68 V), high 3.3 V (the fan's pull-up); duty controls speed: `fan 0` stops, 20 % ≈ 720 rpm, 50 % ≈ 1650–1710 rpm, 100 % 3030 rpm (steady) | Arctic P12 Pro PST; 1800 rpm at 50 % during the scope reading |
| 7.5 | Tach | Fan running | High ≈ 3.16 V, low ≤ 0.4 V, rpm plausible | yes | pass (2026-12-22): scope on J16.3 at `fan 50` (MartinLaza): high 3.2 V (≈ 3.16 V expected), low 0.2 V (≤ 0.4 V); `tach` counts 2 pulses/rev, rpm plausible and follows the duty (see 7.4); 1800 rpm at 50 % |  |

## S8 Flat Panel, servo rail, light (U902, U903, Q901, U1003, Q1004, J13)

| # | Test | Setup | Expected | Pass | Result | Notes |
|---|---|---|---|---|---|---|
| 8.1 | FP_12V off at reset | 12 V on | J13.2 < 0.1 V | yes | | |
| 8.1a | FP_12V on | `exp out 0 0x04` (P02 = 1), nothing on J13 | J13.2 = +12V_IN − ≤ 0.2 V (DMM at J13.2 and TP203); FLT (P03) stays high | yes | pass: 12.13 V, drop ≈ 20 mV, FLT high (2026-12-21) | nothing on J13 |
| 8.2 | eFuse trip (U902) | P02 = 1, load ramp on J13.2 | Trip 3.96–4.84 A; FLT (P03) low; firmware latch | in window | pass (2026-12-23): slow ramp from 10 Ω, held 4.50 A, FLT low as the current rose past it (last sample 4.58 A, INA226 including ≈ 20 mA board idle); `efuse latch on` turned EN off and the output stayed off for the 5 s checked. In an earlier run it carried 4.10 A without a trip | 10 Ω rheostat on J13.2–J13.1, 12.0 V, supply limit 6 A. **Switch-on into a heavy load trips it:** with the slider set to ≈ 3.5 A, FLT went low ≈ 20 ms after EN at 0.6 A, and again in a second try below 10 Ω (last sample 1.38 A). From 10 Ω pin 2 rises in ≈ 45 ms and holds 1.16 A. Suspected, not measured: thermal shutdown while the output ramps (≈ 10 W in the eFuse). A servo stalled at power-up could do the same |
| 8.3 | OVLO | Supply 13.8 → 15.5 V | FP_12V on at 13.8 V, off between 13.94 and 14.95 V (FP) | yes | | |
| 8.4 | **Servo bus, idle** (review 1.6, FP-12) | SERVO_DE = 0, then 1, no servo | Idle high ≥ 3.22 V at J13.4; MCU-side pin never above +3V3 | yes | pass (2026-12-22): servo unplugged, FP_12V on, J13.4 to GND: 3.3 V with `servo de 0` (driver off, open-drain receive) and 3.3 V with `servo de 1` (driver on, TX idle high, push-pull); ≥ 3.22 V | MCU-side pin (PB8) not probed separately; idle sits at +3V3, nothing above it seen. `servo de <0|1>` added to the bring-up firmware for this test |
| 8.5 | **Servo bus with a real STS3215, 1 m cable, 1 Mbit/s** (open point: servo bus driver untested) | `servo ping`, `servo pos` sweep for 10 min | Bus low ≤ 0.45 V (calc 0.42 V at 1 mA servo pull-up); 30 % → 2.0 V rise ≤ 250 ns (calc 197 ns); 0 lost replies in 1000 pings | all three | partial (2026-12-22): STS3215 on J13, powered from J13.2, short leads: 1000 of 1000 pings to id 1 answered with a good checksum; 3000 of 3000 more over 10 min with the scope on J13.4; `servo read 1` position 4091, 12.0 V, 25 °C; motion: goal 3891 then 5 cycles 2048 ↔ 3891, every write acknowledged (err 0x00), landed at 2052 / 3887 each time (≤ 4 counts), 12 V input ≈ 0.10–0.13 A just after each command, servo 33 °C, SERVO_FLT high | Scope on J13.4 (2026-12-22, FNIRSI DPOX180H, 10× probe, short leads): board's ping and the servo's reply (≈ 28 µs later, ≈ 52 µs long) both low at ≈ 0.2 V (≤ 0.45 V pass); board-side 30 % → 2.0 V rise ≈ 10–20 ns at 200 ns/div (driven up to ≈ 2.3 V, then a ≈ 0.5 µs pull-up tail to ≈ 3.1 V); servo-side rise the same (MartinLaza: "servo edge looks the same"), ≤ 20 ns at 500 ns/div, so 30 % → 2.0 V ≤ 250 ns passes in both directions. 1 m cable and the 10 min sweep not run (10 moves only) |
| 8.6 | Servo bus fault | Short J13.4 to J13.2 (12 V) through 100 Ω, then to GND | U903/Q901 survive, MCU pin ≤ 3.6 V; firmware stops after three unanswered packets | survives | | |
| 8.7 | Servo stall | Block the servo | Current ≤ 2.7 A ± 10 % (STS3215 stall), eFuse holds (trip ≥ 3.96 A) | no trip | | |
| 8.8 | **LED sink full scale** (review 2.4, FP-07) | `light 150`; LED string or 1 Ω + diode on J13 | Hardware full scale 147.0–170.8 mA (DAC buffer off, R1020 5.6 k); firmware clamps 150 mA ± 2 % after per-board cal | in range | open (2026-12-22): MartinLaza's 5 V panel (two wires, LEDs only) drops ≈ 2.8 V, so pin 3 sits at ≈ 9.1 V and the 0.6 W cap is reached at ≈ 65 mA; tested up to 60 mA (547 mW) | Full scale needs a load with ≈ 11 V forward drop (pin 3 ≤ 4 V at 150 mA). MartinLaza: "i think that even that intesity is enough" (10 mA on this panel) |
| 8.9 | LED sink 1 mA | `light 1` | 1 mA ± 5 % (FP-07; 50 µA budget); check for drift while a stepper runs (review 1.2 shared ground) | ± 5 % | partial (2026-12-22): `light 1/5/10/20/40/60` on the 5 V panel, 12 V input rise over light off ≈ +2/+5/+13/+19/+45/+67 mA (INA226 ±10 mA at this level); pin 3 9.45 → 9.12 V | No mA meter in the loop: tracks the setpoint, ±5 % not shown; drift while a stepper runs not checked |
| 8.10 | DAC floating | DAC disabled | Sink < 0.1 mA (calc 15.8 µA) | < 0.1 mA | | |
| 8.11 | Q1004 heat | 0.6 W in Q1004 for 15 min | Case temp; TJ ≤ 120 °C estimated (calc 110 °C at 100 K/W) | ≤ 120 °C | pass (2026-12-22): `light 65` on the 5 V panel, pin 3 9.09–9.10 V, 590 mW in Q1004 for 15 min (logged every minute, no drift, SERVO_FLT high); case 35 °C at ≈ 1 min, 37 °C at 4 min, 38 °C at 10 min and at the end (MartinLaza, thermometer). Even with the full 100 K/W of the calc on top of the case, TJ ≤ 38 + 59 = 97 °C. At 10 mA (93 mW) Q1004 was "dead cold" | Case reading on the bench at room temperature, not in the closed box; the case flattens at ≈ 38 °C (peak) and was back at 31 °C a few minutes after returning to 10 mA |
| 8.12 | Readback / pin-3 short (FP-14) | `vsense`; short J13.3 to GND | PA2 ratio 0.128–0.133; firmware sees the short within 10 ms and turns SERVO_EN off | yes | partial (2026-12-22): `vsense` pin 3 = 0.007 V with FP_12V off, 9.53 V with FP_12V on and the sink off (12 V through the panel LEDs), follows the sink setpoint | PA2 ratio against a DMM on J13.3 and the pin-3 short not done |
| 8.13 | *next build:* ESD on J13 (review §5.7) | ±8 kV contact on each pin | No damage; record any reset | yes | | |

## S9 Sensors (U401 + J3, U501/U601 + J4/J5)

| # | Test | Setup | Expected | Pass | Result | Notes |
|---|---|---|---|---|---|---|
| 9.1 | AMB_VDD off at reset | — | Q401 off, AMB_VDD < 0.1 V | yes | | |
| 9.2 | Ambient probe | P11 = 0, probe on J3, `i2c scan` I2C3 | ACK 0x44; AMB_VDD ≈ 2.88 V at the probe; T/RH within ±1 °C / ±5 %RH of reference | yes | partial (2026-12-21): ACK 0x44 on I2C3 with an SHT30 probe (`sht 3 3x`): 23.7 °C, 42.0 %RH, stable; no reference yet, AMB_VDD not measured; 2026-12-22 room point: SHT30 23.3 °C right after plugging in, rising to 24.9 °C / 41 %RH after ≈ 1 min (still settling after handling); MartinLaza's room thermometer 23 °C; on-board SHT40 25.6 °C / 34.8 %RH (IR thermometer 26 °C on the board next to it, so it reads board heat, not room air) | first no 3.3 V at J3: U1901 pin 11 (P11 → Q401 gate) open, Q401 gate stayed at 3.3 V; fixed by reflowing U1901 (MartinLaza). The probe on hand is an SHT30, not the SHT40 of REQ-SN. 4-pin jack wiring, tip to sleeve: white 3.3 V, yellow SDA, red SCL, black GND Settled a few minutes later at 23.97 °C / 42.6 %RH: ≈ 1 K above the 23 °C thermometer, at the ±1 °C limit (thermometer accuracy unknown); no RH reference |
| 9.3 | Ambient bus, long cable | Scope SCL at the MCU, probe on its cable, 100 kHz | Rise within Standard-mode (≤ 1000 ns) with 318 pF (SN-04) | ≤ 1000 ns | | |
| 9.4 | Dew probes | 10 kΩ B3950 NTC on J4/J5 at known temperatures (ice water 0 °C, room, 40 °C) | ADC codes vs SN table (e.g. +30 °C → 1825); temp error ≤ 0.62 K probe, dew-point ≤ 1 K (SN) | in tol. | partial (2026-12-21): J4 room only, raw 2044 = 9.96 kΩ = 25.1 °C (internal SHT40 25.9 °C); J5 open reads 4091 (open-probe detect); 2026-12-22: J4 with the NTC inside MartinLaza's dew heater band (heaters off): raw 2025–2030 = 9.83 kΩ = 25.4 °C, IR thermometer on the band 25.3 °C (room 23 °C) | ice water and 40 °C points open; J5 not tested (no plug). A PT100 plugged in first read 108 Ω (36 mV), as expected for a PT100 Room point agrees within 0.1 K with the band's surface temperature (IR, not a calibrated reference) |
| 9.5 | Open / short probe | Unplug; short | Open reads colder than −40 °C (code > 3997); short hotter than 125 °C (code < 142) (SN-09) | yes | pass on J4 (2026-12-22): open (no plug) raw 4090 (> 3997); tip-to-sleeve short on the J4 pads raw 8–19 (< 142); J5 open raw 4090–4091 | J5 has no plug on hand; the short was across the MJ1-3510 tip and sleeve pads (the switch pads are not connected) |
| 9.6 | *next build:* ESD on J3, J4, J5 | ±8 kV contact | No damage; I2C3 recovers | yes | | |

## S10 System

| # | Test | Setup | Expected | Pass | Result | Notes |
|---|---|---|---|---|---|---|
| 10.1 | Typical rig | Host 5 A + 2 × 1.5 A dew + 1 stepper 0.8 A + fan, 12 V | Input ≈ 10.5 A (PB-02), INA226 warns at 11 A only if exceeded | ≤ 11 A | | |
| 10.2 | **PB-10 spine copper** (REQ-PB open point 11) | 11.5 A through J1 → all outputs; 4-wire drop J1.1 → each BTS7008 VS pad and J1.2 → output GND | Spine loss ≤ 0.14 W = ≤ 1.06 mΩ (derived); calc 0.192 W ≈ 1.45 mΩ. Record; accept 0.19 W or keep open (MartinLaza) | ≤ 0.14 W or accepted | | |
| 10.3 | **PB-08 box thermal** (REQ-PB open points 9, 10; ST-14) | In the case, design-case load, one motor 1.1 A for 3 min; SHT40 U2101 inside + reference | Inside air ≤ 50.5 °C (calc 50.46 °C, 200 J/K, τ ≈ 11 min); fit τ and C_box from the curve | ≤ 50.5 °C | | |
| 10.4 | Firmware 11.5 A latch | Ramp load past 11.5 A for 2 s | Firmware latches (PD0) at 11.5 A ± 2 % (REQ-IP:14); fast trip 10 ms | yes | | |
| 10.5 | Real loads start-up (REQ-PO open point 6, REQ-IP V_ON_LOAD) | Mini PC / camera / hub on outputs; power-up and firmware turn-on; scope +12V_IN, +3V3, NRST | No reset of the MCU; other outputs stay on; record dip depth/length | no reset | | |
| 10.6 | USB firmware update with Host fed | Host load on J6, `dfu`, flash over USB | +12V_IN and J6 stay on (review 2.1) | yes | pass for the ROM bootloader (2026-12-22): 12 Ω on J6, `po po6 on` IS 0.98 A; `dfu`: small dip on the PSU (bring-up `dfu` turns all outputs off first), then 1.1 A in ROM DFU (J6 on through the R1103 pull-up); `dfu-util -D` 45.8 kB flashed, J6 stayed on until the board left DFU; one drop to 15 mA at the re-enumeration (Windows USB sound), when the new firmware started with J6 off | +12V_IN stayed on throughout. Production firmware must not drive J6 low before the jump to DFU, and must start with J6 on (or keep its state), or the Host loses power for the jump and the restart |

---

## Open points and their test step

| Open point | Source | Test |
|---|---|---|
| Crystal drive level (3225, REXT 0 Ω) | REQ-MCU:61, MC-04, memory "crystal 3225" | 3.6–3.9 |
| Servo bus driver untested | Final review 1.6, FP-12 | 8.4–8.6 |
| PB-10 spine copper loss 0.192 W against 0.14 W | REQ-PB open point 11, final review §4 | 10.2 |
| Split shunt calibration and temperature term | IP open point 15, final review §4 | 4.8, 4.9 |
| PB-08 box time constant and heat capacity | REQ-PB open points 9, 10 | 10.3, 6.11 |
| Stepper electrolytic ripple | REQ-ST open point 3 | 6.8 |
| BRA/BRB sense neck, about 10 % low current | Final review §3 | 6.6, 6.7 |
| Fan start current against the eFuse trip (0.997) | FN-02 | 7.3 |
| Capacitive turn-on of real loads | REQ-PO open point 6 | 5.7, 5.9, 10.5 |
| Bootloader and blank-MCU states (R204, R1x03) | Final review 2.1, 2.3 | 3.3, 5.8, 10.6 |
| I²C rise time | REQ-IO open point 1, review §5.6 | 4.2 |
| LED sink ground point and range | Final review 1.2, 2.4, FP-07 | 8.8–8.10 |
| Flat Panel ESD margin | Final review §5.7 | 8.13 (next build, with J13 fitted) |
| XT60 polarity | Final review 1.1 | Next build with J1 fitted; 0.3 checks the lead polarity |
| TPS259470A fitted, auto-retry (firmware latch) | 2026-12-01 review B1, PR #254 | 6.3, 7.2, 8.2 |
| Servo TX loop: PB8 push-pull only while sending (S1), buffer fault current 56 mA (S3) | 2026-12-01 review, PR #255 | 8.5, 8.6 (firmware must follow FP-14) |
| Crystal drive against the reference design (S2) | 2026-12-01 review, PR #256 | 3.6–3.9 |
| Board has no fiducials, connectors overhang the edge (S4) | 2026-12-01 review | JLC order with edge rails and fiducials added by JLC |

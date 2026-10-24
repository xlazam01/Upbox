# High-side switch options for Power Outputs and Dew Channels (issue #15)

Research date: 2026-10-24. Stock and price figures below were read on that date and move daily; ADR 0005 requires re-checking them before the design review and before every order.

## 1. Question and requirements

Which smart high-side switch (or discrete alternative) should drive the Power Outputs and Dew Channels, given that JLCPCB/LCSC availability is a hard filter (ADR 0005)? The earlier topology decision assumed four BTS7008-2EPA (dual) chips; that is re-opened here.

Requirements taken from the decided tickets and ADRs 0004-0006:

- 12 V system, input window 11-15 V, over-voltage cutoff about 15.5 V. Reverse polarity, hot-swap and TVS are upstream, so per-channel reverse-battery protection is nice-to-have only.
- Channels: 2 Power Outputs of about 6 A (camera, mount; one on the Base Unit, one on the Extension Module), 2 Power Outputs of about 3 A (Base Unit), 4 Dew Channels of about 3 A each at about 100 Hz PWM with current sampled during the on-time (2 on the Base Unit, 2 on the Extension Module). Secondary: the Flat Panel Port's high-side Light Output (low current, PWM or constant current).
- Power Outputs are on/off only. One may be "on at power-up" (mount).
- Analog current sense on every channel into an STM32G0B1 ADC (3.3 V) plus fault indication. Firmware latches the channel off on a fault, no automatic retry. The switch must protect itself in hardware (short, overcurrent, over-temperature).
- Schematic rule: one channel per sheet, instantiated N times; channel counts may become odd. Dual-channel parts are a disadvantage, single-channel parts are preferred.
- Board: JLCPCB cheap tier, 2 layers, 1 oz copper, heat sunk into a Hammond 1455N extrusion.
- Derating: semiconductors at most 80 % of rated V and I at maximum ambient.
- JLCPCB rule (ADR 0005): the part must be stocked at LCSC and assemblable by JLCPCB; Basic preferred; every Extended part number adds a setup fee, so one part number for many channels is valuable; the recommendation must name a stocked alternative.

## 2. Candidates and the stock filter

### 2.1 How stock was read, and what could not be read

- Stock, price and Basic/Extended status come from the JLCPCB parts-library backend that serves jlcpcb.com/parts (`/api/overseas-pcb-order/v1/shoppingCart/smtGood/selectSmtComponentList`, queried 2026-10-24) [S12]. That figure is JLCPCB's own assembly stock. The LCSC product pages (lcsc.com) are rendered by script and block automated reads, so LCSC warehouse stock was **not** read independently. The owner should open the LCSC link in the table once before trusting a figure.
- Prices are the JLCPCB quantity-10 tier in USD.
- Every switch below is **Extended**; none is Basic and none is flagged "Preferred" in the API (field `preferredComponentFlag` was false for all of them). So no candidate avoids the Extended fee, and the way to minimise it is one part number. JLCPCB states the fee as $3 per extended component [S13] (read from a search snippet of jlcpcb.com/help/article/pcb-assembly-faqs, not the full page).
- ST datasheets: st.com is unreachable from the research environment (connection reset/timeouts for st.com and st.com.cn). The VN7010AJ numbers below come from a third-party copy of the ST datasheet (DocID027394 Rev 1, May 2015) hosted on static.chipdip.ru [S11]. That is an old revision; ST's current revision may have tighter limits. ST parts other than VN7010AJ were not read at datasheet level.
- TI: only TPS1HB35-Q1 was read at datasheet level [S10].

### 2.2 Candidates that passed the stock filter

"Stock" is the JLCPCB figure; "thin" means under about 500 pieces (below roughly 60 boxes' worth of eight channels). Rdson hot is the datasheet maximum at TJ = 150 °C. IL(NOM) is the datasheet nominal current at TA = 85 °C, TJ at most 150 °C.

| # | Part (LCSC) | Ch. | Stock / $@10 / class | Rdson 25 °C typ / 150 °C max | IL(NOM) | Overload trip | Fault behaviour | Sense ratio kILIS and accuracy | Package |
|---|---|---|---|---|---|---|---|---|---|
| 1 | Infineon BTS7008-1EPP [C534828](https://www.lcsc.com/product-detail/C534828.html) | 1 | 1337 / $1.59 / Extended | 8.8 / 16 mΩ [S1 p27, Table 13] | 11 A [S1 p2, p28] | 69-95 A at -40 °C, 57-85 A at 150 °C [S1 p40, Table 17] | Overload and over-temperature switch off and **latch immediately** (intelligent latch); IS shows IIS(FAULT) 4.4-10 mA [S1 p34, p48] | 14800; ±4.3 % at 10 A, ±4.7 % at 5.5 A, ±5.3 % at 2.8 A, ±12.5 % at 1 A, ±25.5 % at 100 mA [S1 p49, Table 21] | PG-TSDSO-14 [S1 p52] |
| 2 | Infineon BTS7008-1EPA (ordering code BTS70081EPAXUMA1) [C3232437](https://www.lcsc.com/product-detail/C3232437.html) | 1 | 986 / $1.41 / Extended | 9 / 16.4 mΩ [S2 p27] | 10 A [S2 p2] | 65-99 A [S2 p40] | **Automatic retries**: 5 retries, then 1 retry in each of 2 cycles, then latch [S2 p34, p39] | 5400; ±2.8 % at 5.5 and 10 A, ±3.8 % at 2.8 A, ±7.5 % at 1 A [S2 p51-52] | PG-TSDSO-14 [S2 p1] |
| 3 | Infineon BTS7004-1EPP [C534825](https://www.lcsc.com/product-detail/C534825.html) | 1 | 21000 / $1.51 / Extended | 4.4 / 8 mΩ [S3 p27] | 15 A [S3 p2] | 88-132 A [S3 p40] | Immediate latch, as #1 [S3] | 20000; ±5.0 % at 10 A, ±5.4 % at 5.5 A, ±10.5 % at 2 A, ±16.5 % at 450 mA [S3 p49] | PG-TSDSO-14, RthJA 31.8 K/W on 2s2p [S3 p10] |
| 4 | Infineon BTS7040-1EPA [C534837](https://www.lcsc.com/product-detail/C534837.html) | 1 | 2130 / $0.95 / Extended | 19 / 36 mΩ [S5 p27] | 4.5 A [S5 p2] | 34-52 A [S5 p40] | Automatic retries as #2 (same EPA family) [S5] | 1800; ±3.3 % at 4 A, ±3.7 % at 2 A, ±5.4 % at 1 A [S5 p51-52] | PG-TSDSO-14 |
| 5 | Infineon BTS7008-2EPA (dual) [C534830](https://www.lcsc.com/product-detail/C534830.html) | 2 | 2837 / $1.00 / Extended | 16 mΩ max per channel [S4 p27] | 7.5 A per channel [S4 p28] | not read | Automatic retries (EPA) [S4] | 5450; one shared IS pin multiplexed by DSEL [S4 p14] | PG-TSDSO-14, RthJA 30.9 K/W [S4 p10] |
| 6 | Infineon BTT6030-1ERA [C534863](https://www.lcsc.com/product-detail/C534863.html) | 1 | 2887 / $2.30 / Extended | 31 / 62 mΩ [S7 p15] | 6 A [S7 p15] | 60-88 A (IL5(SC)) [S7 p22] | Over-temperature latch [S7 p2] | 2200 [S7 p2] | PG-TDSO-14, RthJA 27 K/W [S7 p9] |
| 7 | ST VN7010AJTR [C2149959](https://www.lcsc.com/product-detail/C2149959.html) | 1 | 2340 / $0.92 / Extended | 10 / 20 mΩ (at 5 A) [S11 p8] | not stated in the Rev 1 table | 65-130 A (ILIMH) [S11 p11] | Configurable latch-off on over-temperature or power limitation, reset by a FaultRST pin [S11 p1, p11] | K ≈ 4720 at 6 A with ±10 %; ±15 % at 1.5 A; ±20 % at 0.9 A [S11 p11-12]. MultiSense pin shared with SEn/SEL0/SEL1 selection pins [S11 p12] | PowerSSO-16, RthJA 55 K/W on 2s0p 2 cm² [S11 p8] |
| 8 | Infineon BTS6143D [C95232](https://www.lcsc.com/product-detail/C95232.html) | 1 | 6829 / $1.96 / Extended | 10 / 24 mΩ [S9 p3] | about 14 A [S9 p3] | 110 A limit at 6 V [S9 p4] | Short-circuit latch, thermal restart [S9 p1] | 10000, accuracy not characterised below IL(MIN) 50 mA [S9 p6] | PG-TO252-5 (datasheet is Rev 1.0, 2007) |

Further stocked parts that were looked at but not taken to the table, with reason:

- Duals BTS7020-2EPA [C534835](https://www.lcsc.com/product-detail/C534835.html) (2730), BTS7040-2EPA [C534839](https://www.lcsc.com/product-detail/C534839.html) (2905), BTS7080-2EPA [C534840](https://www.lcsc.com/product-detail/C534840.html) (1944): same dual objections as #5, and 3.5 A (BTS7040-2EPA) and 3 A (BTS7080-2EPA) nominal per their datasheet summaries; the BTS7020-2EPA datasheet was not read (JLCPCB listing says 5 A).
- BTT6050-1ERA [C534868](https://www.lcsc.com/product-detail/C534868.html) (1768, $1.17): 100 mΩ hot, 4.5 A nominal, kILIS 1500 [S8 p2]; dominated by #4 for 3 A.
- ST VN7050AJTR [C503074](https://www.lcsc.com/product-detail/C503074.html) (501), VN7050ASTR [C443993](https://www.lcsc.com/product-detail/C443993.html) (2479, SO-8), VND7050AJTR [C443997](https://www.lcsc.com/product-detail/C443997.html) (dual, 3092): only the JLCPCB listing attributes were read (50 mΩ class, 4-28 V); not evaluated at datasheet level because st.com was unreachable.
- BTS7002-1EPP via BTS70021EPPXUMA1 [C2680407](https://www.lcsc.com/product-detail/C2680407.html) (615, $3.17): 2.6 mΩ class, 21 A; oversized and twice the price.

### 2.3 Rejected by the stock filter or by a hard figure

| Part | Why |
|---|---|
| BTS7008-1EPA as C534827 | 0 in stock. The same silicon is stocked under C3232437 (row 2 above). |
| BTS7006-1EPP C534826 / BTS7002-1EPP C534824 / BTS7008-2EPZ C7423909 | 0 in stock. |
| BTS7006-1EPP as C2150077 / C3232304 | 47 / 74 in stock: too thin. |
| BTS7012-2EPA C534834, BTT6020-1ERA C534861, BTT6010-1ERA C534858 | 3 / 2 / 34 in stock. |
| BTS50xxx TO-220/TO-263 family (BTS50015, BTS50055, BTS50080 etc.) | Almost all 0 in stock; the stocked ones (BTS500151TADATMA2 C2150052, 250 pcs, $7.25) are 3 mΩ, 33 A parts costing about five times the PROFET+2. |
| TI TPS1HB35A/B/C/F C3230077 (159) / C3230079 (40) / C3230074 (80) / C3230072 (95) | Thin stock. Technically attractive current limit (adjustable 2-22 A [S10 p1, p7]) but 70 mΩ hot maximum [S10 p6] means 2.5 W at 6 A. |
| TI TPS1HA08x C2150170 (25) / C2150178 (2), TPS2HB16x (2-32) | Thin stock. |
| TI TPS1HC100B C3230071 (2768, $1.06) | Stocked, but listed as 2.5 A / 100 mΩ (listing attribute, datasheet not read); a 3 A Dew Channel exceeds its rating, so it fails the 80 % rule. |
| onsemi NCV8460A C424245 | 421 in stock, SOIC-8 with 60 mΩ class (listing attribute); datasheet not read; no thermal pad, so not suitable for 6 A on a 2-layer board. |
| Infineon ITS428L2 C538480 | 1492 in stock, but listed at 60 mΩ and -30 to +85 °C (JLCPCB listing attributes; datasheet not read): hot Rdson and the 85 °C ceiling leave no margin at 6 A. |
| BTT6030-1ERA (row 6) | Passes stock, fails thermals and derating at 6 A (section 3). |

### 2.4 Discrete option (P-FET plus separate sense and protection)

A 6 A high-side channel from parts: a P-channel FET (for example AO4407A, [C16072](https://www.lcsc.com/product-detail/C16072.html), SOIC-8, Extended, 11537 pcs, $0.34), a 2N7002 level shifter ([C8545](https://www.lcsc.com/product-detail/C8545.html), Basic, $0.016), a 5 mΩ 2512 shunt ([C108931](https://www.lcsc.com/product-detail/C108931.html), Extended, $0.13), a current-sense amplifier (for example INA199A2 [C131913](https://www.lcsc.com/product-detail/C131913.html), Extended, $0.32), and a comparator plus latch for hardware short-circuit shutdown (LM393 [C7955](https://www.lcsc.com/product-detail/C7955.html), Basic, $0.066 for two channels), plus passives.

- No Basic P-FET suitable for 6 A exists in the library (the only Basic P-FET found, AO3401A [C15127](https://www.lcsc.com/product-detail/C15127.html), is a 4 A SOT-23 part with 47 mΩ at 10 V; it cannot carry 6 A).
- Part cost is about $1.0-1.2 per channel including passives, which is no cheaper than the integrated switch at $1.59, and it needs three or four unique Extended part numbers instead of one.
- Board area is roughly four to five times larger (SOIC-8 + 2512 shunt + SOT-363 amplifier + SOT-23 + comparator).
- It has no open-load detection, no automatic over-temperature shutdown and no fast short-circuit protection unless the comparator, latch and gate pull-down are added and tuned. That is the work the smart switch already does, and ADR 0005 / the fault policy ask the switch to protect itself.
- Conclusion: rejected. The only gain is lower Rdson and a settable trip current, which is not needed at 6 A.

## 3. Thermal check at 6 A and 3 A

Method: conduction loss P = I² × RDS(on),150 °C max from the datasheet (conservative, because the real junction is cooler than 150 °C), then TJ = TA + P × RthJA. TA = 50 °C inside the box is an **assumption**; the requirement text gives no maximum ambient. Three board cases are shown for the Infineon TSDSO-14 parts:

- 121 K/W: footprint copper only on a 1s0p board, from Figure 10 of the BTS7008-1EPP datasheet at 0 mm² cooling area [S1 p12]. The datasheet board has 70 µm copper, so a 1 oz (35 µm) two-layer board will be worse than this; treat the 121 K/W column as optimistic for pad-only layouts.
- 51 K/W: about 300 mm² of copper around the pad (same figure, read from the curve) [S1 p12].
- 34 K/W: the datasheet's 2s2p reference board, 33.7 K/W [S1 p10]. This is not reachable on a 2-layer 1 oz board unless the pad is thermally coupled to the extrusion.

| Part | 6 A: loss | TJ at 121 / 51 / 34 K/W | 3 A: loss | TJ at 121 / 51 / 34 K/W |
|---|---|---|---|---|
| BTS7008-1EPP (16 mΩ) | 0.58 W | 120 / 79 / 70 °C | 0.14 W | 67 / 57 / 55 °C |
| BTS7008-1EPA (16.4 mΩ) | 0.59 W | 121 / 80 / 70 °C | 0.15 W | 68 / 58 / 55 °C |
| BTS7004-1EPP (8 mΩ) | 0.29 W | 85 / 65 / 60 °C | 0.07 W | 59 / 54 / 52 °C |
| BTS7040-1EPA (36 mΩ) | 1.30 W (above its 4.5 A rating) | 207 / 116 / 94 °C | 0.32 W | 89 / 67 / 61 °C |
| BTT6030-1ERA (62 mΩ) | 2.23 W | 320 / 164 / 126 °C | 0.56 W | 118 / 78 / 69 °C |
| TPS1HB35 (70 mΩ) | 2.52 W | 355 / 179 / 136 °C | 0.63 W | 126 / 82 / 71 °C |
| VN7010AJ (20 mΩ), 55 K/W only | 0.72 W | 90 °C at 55 K/W | 0.18 W | 60 °C at 55 K/W |
| BTS7008-2EPA, both channels at 6 A (one package) | 1.15 W | 189 / 109 / 89 °C | n/a | n/a |

Reading of the table:

- The BTS7008-1EPP and BTS7004-1EPP are comfortable at 6 A even on the weakest pad-only case (BTS7008-1EPP reaches 120 °C only with footprint copper alone; any real copper area or extrusion coupling brings it to 70-80 °C).
- BTT6030-1ERA and TPS1HB35 fail at 6 A on a 2-layer 1 oz board. BTT6030-1ERA's own datasheet rates 6 A as nominal (100 % of rating, breaking the 80 % rule), while the BTS7008-1EPP's 11 A makes 6 A 55 % of rating [S1 p28, S7 p15].
- BTS7040-1EPA is fine at 3 A (0.32 W) but not at 6 A (rated 4.5 A).
- A dual BTS7008-2EPA with both channels at 6 A dissipates 1.15 W in a single 4.9 × 3.9 mm package. Its 7.5 A per-channel rating also puts 6 A at exactly 80 % [S4 p28], the maximum the rule allows.

Dew Channel PWM adds switching loss. Estimate: the datasheet slew rate of 0.16-0.39 V/µs, typically 0.27 V/µs [S1 p27], gives an edge time of about 50 µs at 13.5 V. At 3 A, two edges cost about 2.0 mJ per period, or about 0.2 W at 100 Hz. The datasheet gives EON 1.5 mJ plus EOFF 1.65 mJ at VS = 18 V [S1 p29], which at 100 Hz is 0.31 W; I treat 0.2-0.3 W as the range. So a Dew Channel on the BTS7008-1EPP dissipates about 0.35-0.45 W in total (0.14 W conduction plus switching), giving TJ about 91-103 °C at 121 K/W (footprint copper only) and about 67-72 °C at 51 K/W. This should be re-checked against measured edge times; it is an estimate from datasheet slew, not a datasheet number.

Heat sinking caveat: the exposed pad of the PROFET+2 TSDSO-14 package is the VS (12 V) pin [S1 p6, Table 2]. The pad copper is therefore live. It can double as the cooling area as a 12 V copper pour, but coupling it to the extrusion requires an electrically insulating interface.

## 4. Recommendation

### 4.1 One part for everything: Infineon BTS7008-1EPP ([C534828](https://www.lcsc.com/product-detail/C534828.html))

Use the single-channel BTS7008-1EPP for all eight channels (2 × 6 A, 2 × 3 A Power Outputs, 4 Dew Channels). Reasons:

- Fits every channel with margin: 11 A nominal makes 6 A 55 % and 3 A 27 % of rating (limit 80 %) [S1 p28]. Voltage: absolute maximum 28 V [S1 p7, Table 3], so the 15.5 V cutoff is 55 %. Against the 18 V "normal operation" ceiling [S1 p9, Table 5] it is 86 %, see open question 1.
- Thermal: 0.58 W at 6 A, 0.14 W at 3 A plus PWM losses (section 3). No part in the stocked field is clearly better apart from the BTS7004, which gains only lower loss.
- Sense accuracy is the best of the immediate-latch parts at the 3 A Dew Channel operating point (±5.3 % at 2.8 A, ±4.7 % at 5.5 A, ±4.3 % at 10 A) [S1 p49]. With the recommended 1.2 kΩ sense resistor [S1 p41], 3 A gives about 0.24 V and 6 A about 0.49 V at the ADC, roughly 300 and 600 counts of 4096, so the 3.3 V ADC range is fine; the IS fault current of 4.4-10 mA [S1 p48] saturates the pin, so a clamp is needed (the datasheet application circuit shows one, Figure 37 [S1 p50]).
- Fault behaviour matches the decided fault policy literally: overload or over-temperature switches the channel off and it stays latched until IN is held low for 40-100 ms or DEN is pulsed for 50-150 µs [S1 p34-36, p39 Table 16]. There is no automatic retry. At 100 Hz PWM the IN low time (under 10 ms) is shorter than the latch reset delay, so a latched channel stays off until firmware deliberately resets it.
- Sense settles within 5 µs typical (40 µs maximum) of enabling diagnostics, after a switch-on time of 130 µs typical (210 µs maximum) [S1 p26, p48]. At 100 Hz (10 ms period) the on-time sample window is not a problem down to a duty of a few percent.
- Logic: input thresholds 0.8-2 V [S1 p14, Table 7], so 3.3 V STM32 outputs drive IN directly.
- Single-channel, so the one-channel-per-sheet rule is met with no wasted half chip. One Extended part number on the board: one setup fee.
- Price: $1.59 at 10 pcs, about $12.70 of switches per fully built box (Base Unit plus Extension Module).

### 4.2 Named stocked alternatives

1. **BTS7004-1EPP [C534825](https://www.lcsc.com/product-detail/C534825.html)** (21000 in stock, $1.51). Same family, same PG-TSDSO-14 footprint and the same pins IN, DEN, IS and VS pad [S1 p5, S3 p5]. Use it as the stock-risk fallback: the BTS7008-1EPP has 1337 in stock against 21000 here. Differences: kILIS 20000 and weaker accuracy at 3 A (±10.5 % at 2 A, ±5.4 % at 5.5 A) [S3 p49], and a higher overload trip of 88-132 A [S3 p40]. It needs only a firmware calibration constant and a re-checked sense resistor.
2. **BTS7008-1EPA (BTS70081EPAXUMA1) [C3232437](https://www.lcsc.com/product-detail/C3232437.html)** (986 in stock, $1.41). Same footprint (pins 1-4 are GND, IN, DEN, IS; the EPA leaves several OUT pins unconnected, so a footprint tying pins 8-14 except 11 as OUT serves both) [S2 p5]. Better sense accuracy (±2.8 % at 5.5 A, ±3.8 % at 2.8 A) [S2 p51-52], but 5 automatic hardware retries and 2 more retry cycles before it latches [S2 p34, p39], which contradicts "no automatic retry" unless the owner accepts that the first fault flag is acted on in firmware while the chip retries a few times.
3. **ST VN7010AJTR [C2149959](https://www.lcsc.com/product-detail/C2149959.html)** (2340, $0.92) is the cross-vendor alternative; its current limit is 65-130 A (ILIMH) [S11 p11], its Rev 1 sense accuracy is looser (±10 % at 6 A, ±20 % at 0.9 A) [S11 p11-12], and it needs multiplexing pins SEn/SEL0/SEL1 and a FaultRST pin. Different footprint (PowerSSO-16) and different firmware calibration, so it is a redesign alternative, not a pin-compatible one. Verify against the current ST datasheet first.

### 4.3 Cheaper split option (not recommended, shown for the owner)

BTS7008-1EPP ×2 for the 6 A outputs and BTS7040-1EPA ([C534837](https://www.lcsc.com/product-detail/C534837.html), $0.95, 2130 stock) ×6 for the 3 A Power Outputs and Dew Channels. Saves about $3.8 per box in switches against one more $3 Extended setup fee per order, so it is cheaper from the first board. Costs: a second unique part, a footprint with the same 14 pins, and the BTS7040-1EPA's automatic retry behaviour (EPA family) [S5], which conflicts with the decided no-retry fault policy. Not recommended unless the owner cares about the $3.8, and the EPA retry issue is resolved.

### 4.4 One-channel-per-sheet consequence

With BTS7008-1EPP every channel is the same sheet, instantiated 8 times, with no shared pins between channels and no wasted half chip when a count is odd. Cost to the pin map (#21): three signals per channel (IN, DEN, IS) = 24 signals for eight channels, of which eight are ADC inputs. The dual BTS7008-2EPA shares DEN and one multiplexed IS pin per chip (IN0, IN1, DEN, DSEL, IS, five signals per two channels) [S4 p14], which would save about 8 MCU signals. But the shared IS pin means two channels cannot be sampled at the same instant, which is awkward with two independent 100 Hz Dew PWM phases, and a 6 A + 6 A pair concentrates 1.15 W in one package. DEN may be shareable across single-channel parts if diagnostics can stay always enabled; confirm on the bench (open question 3).

### 4.5 Flat Panel Port Light Output (secondary)

The BTS7008-1EPP also fits: it switches a low-current LED or EL load and tolerates PWM, the 0.27 V/µs edges are gentle for EMI, and the sense output is not needed there. It is a switch, not a current regulator: constant-current drive is not possible, and below 250 mA the sense accuracy is ±16.5 % or worse [S1 p49], so the Light Output should be treated as unmetered PWM. For a constant-current LED panel a separate LED driver is needed on the Light+ pin; that is outside this ticket.

## 5. Open questions for the owner

1. **Voltage rating basis for the 80 % rule.** 15.5 V cutoff is 55 % of the 28 V absolute maximum VS [S1 p7] but 86 % of the 18 V normal-operation ceiling [S1 p9]. Which one counts as "rated"? If 18 V is the rating, the 12 V-class PROFET+2 fails the rule without a recorded exception, and the stocked 24 V-class alternative found (BTT6030-1ERA, 5-36 V) fails thermally and on current derating at 6 A.
2. **No adjustable current limit.** The PROFET+2 trips only at the overload threshold of 57-95 A (BTS7008-1EPP) [S1 p40], plus thermal shutdown; a 15 A fault on a 6 A port is not hardware-limited until the junction trips. The decision "firmware latches off on fault" therefore needs a firmware overcurrent threshold from the sense current in addition to the hardware trip. The TI TPS1HB35 has an adjustable limit (2-22 A) [S10 p1] but is not stocked in depth. Is a firmware overcurrent trip acceptable?
3. **Short-circuit surge versus the hot-swap limit.** A hard short on an output draws the overload trip current (up to ~95 A) for microseconds from the bulk capacitance while the hot-swap limit is about 18 A. Check the board's output capacitance and the XT30 wiring in the power budget (#29).
4. **Mount "on at power-up".** Switch-on without firmware needs a pull-up on that channel's IN to a rail that is up before the MCU (IN threshold 0.8-2 V, 10 µA at 2 V [S1 p14]); the STM32 pins float during reset. Confirm the rail and an override path for "protected from accidental switch-off".
5. **Latch semantics for EPA versus EPP.** If the owner accepts hardware retries, the BTS7008-1EPA gives better sense accuracy; otherwise stay with the EPP.
6. **Maximum ambient inside the Base Unit** (the assumed 50 °C needs confirming) and whether the exposed pad (VS) is poured as copper area or isolated and bonded to the extrusion.
7. **Stock depth.** 1337 pcs of C534828 is enough for a small run but not a large one; accept the BTS7004-1EPP footprint-compatible fallback, or build a footprint that serves both.
8. **DEN sharing.** Can DEN be tied high or shared so IN and IS are the only per-channel pins? Needs a bench check; the datasheet defines DEN low as IS high-impedance and uses it for latch reset [S1 p14].
9. **Capacitor and reverse-battery components.** The datasheet marks CVSGND as required when the overload protection triggers and the retries differ from the specified number [S1 p9, Table 5 note]; confirm the recommended external components (Figure 37, [S1 p50]) in the channel sheet (#28).

## 6. Sources

Manufacturer datasheets (all fetched 2026-10-24). Infineon page numbers are the printed page numbers.

- S1: Infineon BTS7008-1EPP, Rev 1.11, 2024-07-29: https://www.infineon.com/assets/row/public/documents/10/49/infineon-bts7008-1epp-datasheet-en.pdf (Table 1 p2; Table 2 pins p6; Table 3 p7; Table 5 p9; Table 6 p10; Fig. 10 p12; Table 7 p14; Table 12 p26-27; Table 13 p27-29; Table 14-16 p34, p39; Table 17 p40; Table 19-21 p47-49; Fig. 37 p50; package Fig. 38-39 p52).
- S2: Infineon BTS7008-1EPA, Rev 1.11, 2024-07-29: https://www.infineon.com/assets/row/public/documents/10/49/infineon-bts7008-1epa-datasheet-en.pdf (Table 1 p2; Table 13 p27; 8.3.1 p34; Table 16 p39; Table 17 p40; Table 21 p51-52).
- S3: Infineon BTS7004-1EPP, Rev 1.11: https://www.infineon.com/assets/row/public/documents/10/49/infineon-bts7004-1epp-datasheet-en.pdf (Table 1 p2; Table 6 p10; Table 13 p27; Table 17 p40; Table 21 p49).
- S4: Infineon BTS7008-2EPA, Rev 1.21: https://www.infineon.com/assets/row/public/documents/10/49/infineon-bts7008-2epa-datasheet-en.pdf (Table 1 p2; DSEL p14; Table 6 p10; Table 13 p27-28). Sibling duals BTS7040-2EPA and BTS7080-2EPA: .../infineon-bts7040-2epa-datasheet-en.pdf and .../infineon-bts7080-2epa-datasheet-en.pdf (Table 1 p2).
- S5: Infineon BTS7040-1EPA, Rev 1.11: https://www.infineon.com/assets/row/public/documents/10/49/infineon-bts7040-1epa-datasheet-en.pdf (Table 1 p2; Table 13 p27; Table 17 p40; Table 21 p51-52).
- S6: Infineon BTS7010-1EPA, Rev 1.11 (Table 1 p2 read only: 19.5 mΩ hot, 9 A, kILIS 5000): https://www.infineon.com/assets/row/public/documents/10/49/infineon-bts7010-1epa-datasheet-en.pdf
- S7: Infineon BTT6030-1ERA, Rev 1.00, 2019-03-09: https://www.infineon.com/assets/row/public/documents/10/49/infineon-btt6030-1era-datasheet-en.pdf (Table 1 p2; RthJA p9; Table p15; IL5(SC) p22).
- S8: Infineon BTT6050-1ERA: https://www.infineon.com/assets/row/public/documents/10/49/infineon-btt6050-1era-datasheet-en.pdf (Table 1 p2 only).
- S9: Infineon BTS6143D, Rev 1.0, 2007-02: https://www.infineon.com/assets/row/public/documents/10/49/infineon-bts6143d-datasheet-en.pdf (p1, p3, p4, p6).
- S10: TI TPS1HB35-Q1, SLVSE18B: https://www.ti.com/lit/ds/symlink/tps1hb35-q1.pdf (p1 features; Electrical Characteristics p6-7: RON 70 mΩ max at 150 °C, KSNS 2000, current-limit options).
- S11: ST VN7010AJ, DocID027394 Rev 1, May 2015, **third-party copy** (ST's own URL https://www.st.com/resource/en/datasheet/vn7010aj.pdf was unreachable): https://static.chipdip.ru/lib/455/DOC027455557.pdf (Table 4 p8; Table 5 p8; Table 8 p11; Table 9 p11-12). Treat as unverified against ST's current revision.

Stock, price and class (all read 2026-10-24):

- S12: JLCPCB parts library (the backend of https://jlcpcb.com/parts), queried per LCSC number, and the LCSC product page for each part at `https://www.lcsc.com/product-detail/<Cxxxxx>.html` (links in the tables). LCSC pages themselves could not be read automatically.
- S13: JLCPCB extended-part fee, $3 per extended component: https://jlcpcb.com/help/article/pcb-assembly-faqs (read through a search result excerpt).
- Project inputs: GitHub issues #5, #10, #15; `docs/adr/0004`, `0005`, `0006`; `GLOSSARY.md`.

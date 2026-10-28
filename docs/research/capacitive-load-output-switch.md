# Capacitive-load output switch for the Host, camera and hub outputs: research

Input for decisions B1 and B2 of the [2026-10-28 triage](../reviews/2026-10-28-triage.md): which switch, or which addition to the BTS7008-1EPP, lets a Power Output start a large capacitive load without latching off. Terms follow `GLOSSARY.md` (Power Output, Host Output, Dew Channel, Base Unit).

Researched 2026-10-28. All datasheets were read on 2026-10-28. Source tags: **[P]** primary (manufacturer datasheet or product page), **[L]** JLCPCB parts backend (price and stock only, read 2026-10-28 with the same endpoint as `hw/tools/parts/jlc_stock.py`), **[I]** inferred by me, not stated by a source. Page numbers are PDF pages. Section 8 lists what could not be verified.

## 0. Summary for the reviewer

1. Every BTS7008 output latches when it switches on into more than about **146 µF** (0.39 V/µs slew against the 57 A minimum overload trip). The Host (2.2 mF), a cooled camera and a powered hub can all exceed that. [P] BTS7008-1EPP Rev 1.11.
2. The TPS259470L already on the board (×4, fee paid) has an **active current limit and a capacitor-set output slew (dVdt)**, 2.7–23 V, 28 V abs max, 5.5 A continuous, true reverse blocking, an analog current monitor and a fault pin. It charges 2.2 mF at 16.5 V in 0.22–1.06 s with 47 nF on dVdt, at 1.33 W average or less. [P] TPS25947 SLVSFC9C.
3. As the **only** switch on the 5 A Host it is marginal: 5.5 A is its IMAX, its ILIM tops out at 6 A ±10 % (5.4 A minimum, below the 5.5 A firmware slow trip), and it reaches TJ 107 °C at 5.5 A (limit 100 °C). It also puts about 0.9 W more heat in the box than the BTS7008 at that current, which breaks PB-08 (box at 49.6 °C of 50 °C). [P] + [I]
4. **Recommended: keep the BTS7008 and add a TPS259470L in parallel as a pre-charge path on the Host Output** (and optionally on the two 3 A outputs). The eFuse ramps the output slowly. Its open-drain `AUXOFF` goes high only once its inrush is complete, and it drives the BTS7008 `IN` bias. The BTS7008 then switches on with almost no voltage across it, so no inrush flows through it, and it carries the load at 8.8 mΩ with its existing IS sense path. No new unique part ($0 fee), no extra heat in steady state, and the Host still comes on with the rail with no MCU. [I] (design proposal built on the two datasheets).
5. The best single-part alternative is **TI TPS16630PWPR** (C1849461, 1 233 in stock, about $1.96 at 30+): 60 V, 6 A ±7 % active current limit, dVdT ramp plus **thermal regulation during start-up** ("charges large and unknown capacitive loads"), IMON 27.9 µA/A, FLT, PGOOD, enabled by default (SHDN floats high). It costs one new Extended part ($0.61/box) and conducts about 1.1–1.4 W at 5.5 A, so PB-08 would need a re-run. It has no reverse blocking. [P] TPS1663 SLVSET9G.
6. Ruled out: TPS2595x, TPS25940/2, TPS25985 (20 V abs max, below the 24.4 V clamp); TPS1641x (1.8 A); BTG7090 (2 A class, and capacitive mode needs a 22–38 kHz PWM on IN, so no MCU-less power-up); TPS1HB08/TPS1HC, BTG70xx in TSDSO-14, NIS5420/NIS5132, AOZ1398x, SGM25xx (no usable JLCPCB stock); TPS25982 (only the circuit-breaker / 16.9 V OVLO variant is stocked, its OVLO overlaps the 16.49 V rail, and its junction range starts at −15 °C).
7. **The open risk no part removes:** how much current the Host (and camera) draws *while* its input is still ramping. A load that starts at 9 V and takes 3 A adds up to 22 W in the series FET during the ramp. Measure the actual Host at plug-in before freezing the ramp time (section 7, open question 1).

## 1. Question and constraints

The review found that the BTS7008-1EPP cannot start large capacitive loads ([STRICT2-01](../reviews/2026-10-28-strict.md), blocker, and [STRICT2-03](../reviews/2026-10-28-strict.md), major; triage [B1/B2](../reviews/2026-10-28-triage.md)). The user wants a switch that **limits current instead of latching**, or has programmable dV/dt, and that could be reused elsewhere.

| Constraint | Value | Source |
|---|---|---|
| Rail the outputs see | `+12V_IN`, behind the LM5069 hot-swap. Hardware OVLO off 14.72–16.49 V; the LM74800 cut-off ahead of it opens at 15.17–16.69 V. Design maximum 16.5 V | REQ-IP decided inputs, deviations table |
| Transient on the rail | SMCJ15A clamp **24.4 V** | REQ-PO open point 4, REQ-IP IP-11 |
| Outputs concerned (Base Unit) | Host Output J6 5 A (firmware slow trip 5.5 A / 2 s, fast trip 7.5 A / 10 ms), on at power-up through `IN_BIAS` = +3V3; two 3 A Power Outputs (camera, mount or hub; slow trip 3.3 A). Dew Channels are resistive and stay on the BTS7008 | CONN open point 1, REQ-PB, REQ-PO |
| Capacitive loads | Host up to **2.2 mF** (decided #124). Camera and hub: unknown; **470 µF** taken here as the comparison case [I] | REQ-IP |
| Upstream current limit | LM5069 VCL 48.5–61.5 mV over 2.5 mΩ, about 19–25 A, with a 9.3–29.6 ms fault timer. Any downstream inrush above that pushes the hot-swap into its limit | `hw/calc/input_protection.py:64`, REQ-IP |
| Box heat | PB-08 design case 2.8 W, about 49.6 °C of the 50 °C limit; the box is modelled at about 3.4 K/W | REQ-PB |
| Today's sense path | BTS7008 IS → RSENSE 1.5 kΩ → 470 Ω → 3.3 V zener → ADC, kILIS 14 800 ±4.3 % | REQ-PO, `hw/calc/power_output.py` |
| Cost model | JLCPCB Economic PCBA: $3.07 per unique Extended part per order, Preferred/Basic exempt; batch of 5 boxes, so **$0.61/box per new unique Extended part** | [2026-10-27 triage A9](../reviews/2026-10-27-triage.md) |

## 2. How the board does it now, and why the BTS7008 latches

All from BTS7008-1EPP datasheet Rev. 1.11, 2024-07-29 (`hw/datasheets/infineon-bts7008-1epp-datasheet-en.pdf`). [P]

- **Switch-on slew is fixed:** (dV/dt)ON 0.16 / 0.27 / 0.39 V/µs at VS = 13.5 V, 30–70 % of VS (p27, Table 12, P_7.4.5.6). There is no pin to slow it.
- **Overload trips, it does not regulate:** IL(OVL0) is 69–95 A at −40 °C, 67–95 A at 25 °C and **57–85 A at 150 °C** (p40, P_8.7.21.1/.7/.8). When IL ≥ IL(OVL) the channel switches off and the latch sets (p33). It is cleared only by IN low for longer than tDELAY(LR) (40–100 ms) or by a DEN pulse (p35, §8.3.1, Figures 26–28).
- **Capacitor current at turn-on** is C × dV/dt: 2.2 mF gives 352–858 A, and 470 µF gives 75–183 A, against the 57 A trip. The largest capacitance that never trips is 57 A / 0.39 V/µs = **146 µF**. [I] arithmetic, matches the reviewer's figure.
- **Power-up:** with IN high the channel turns on once VS > VS(OP), 2.0–4.1 V rising (p18, Table 9). After an undervoltage it restarts after tDELAY(UV) (p17, §6.2). So the Host's capacitance does not simply "ride up with the rail" from 4 V, which is `V_ON_LOAD`, an `assume()` in `input_protection.py:136` (STRICT2-01).
- **Inverse current:** with VOUT > VS a current flows back through the output stage, ON or OFF, and no protection is active during inverse current (p23–24, §7.3.1; IL(INV) −11 A, p28). Back-feed from a Host or hub reaches `+12V_IN`; the LM74800 then blocks it from the input connector (REQ-IP IP-02).
- **What works well and must not be lost:** 8.8 mΩ typical, RDS(ON)_150 16 mΩ max (p27); a proportional IS current sense the ADC already reads (PO-04 to PO-06); and 0.40–0.48 W at 5–5.5 A, which keeps PB-08 inside 50 °C.

## 3. Candidate comparison

Electrical data from each manufacturer's datasheet (section 9); LCSC/JLCPCB data [L]. "Price" is the JLCPCB unit price at the 10+ and 30+ tiers (5–25 boxes need 5–75 pieces). "Fee" is the Economic-PCBA setup fee per box if the part is new to the board.

| Part | Type | VIN op / abs max | ILIM range, accuracy | On overcurrent | Inrush control | Current monitor | Fault flag | RON | Package | LCSC | Class | Price 10+/30+ | Stock | Fee/box |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **BTS7008-1EPP** (today) | smart high-side | 3.1–28 V / 28 V | trip IL(OVL0) ≥ 57 A, not settable | **latch** (tDELAY(LR) or DEN reset) | none; 0.16–0.39 V/µs fixed | IS, kILIS 14 800 ±4.3 % | IS fault current | 8.8 mΩ typ, 16 mΩ at 150 °C | PG-TSDSO-14 | C534828 | Ext | $1.59 / $1.41 | 1 326 | on board |
| **TPS259470L** | eFuse, back-to-back FETs | 2.7–23 V / 28 V | 0.5–6 A, ±10 % above 1 A | **active current limit** after ITIMER blanking; latches only on thermal shutdown (L) or retries (A) | dVdt capacitor; ITIMER | ILM, 182 µA/A typ, ±6 % ≥ 1 A | FLT (OD), AUXOFF (OD) | 28.3 mΩ typ, 45 mΩ max | VQFN-HR-10 2×2 | C3662793 | Ext | $1.19 / $1.04 | **194** | on board (×4) |
| TPS259470A | as above, auto-retry | same | same | current limit, auto-retry after TSD | same | same | same | same | same | C3662799 | Ext | $1.07 / $0.95 | 2 841 | $0.61 unless it replaces the L everywhere |
| **TPS16630** | eFuse, single FET | 4.5–60 V / 67 V | 0.6–6 A, ±7 % | active current limit for 129–202 ms, then latch (MODE open) or auto-retry (MODE to GND) | dVdT capacitor **plus thermal regulation at 136–154 °C during power-up** (timeout 1.1–1.5 s) | IMON, 27.9 µA/A (26.22–29.58 for 2–6 A) | FLT, PGOOD (OD) | 30 mΩ typ, 53 mΩ max | HTSSOP-20 (PWP) or VQFN-24 | C1849461 (PWP) | Ext | $2.24 / $1.96 | 1 233 | $0.61 |
| TPS26632 | eFuse + B-FET driver | 4.5–60 V / 67 V | 0.6–6 A, ±7 % | as TPS1663; adds output power limit | as TPS1663 (timeout 2.9 s max) | IMON 27.9 µA/A | FLT, PGOOD | 30 mΩ typ | VQFN-24 4×4 | C1850278 | Ext | $3.00 / $2.69 | 1 680 | $0.61 (+ external N-FET for reverse blocking) |
| TPS25982 | eFuse, single FET | 2.7–24 V / 30 V | 2–15 A, ±8 % | L: active current limit; O: circuit breaker | dVdt; TSD | IMON 246 µA/A ±3 % | PG | 2.7 mΩ typ | VQFN-24 4×4 | C2155761 (TPS259827ON, CB + 16.9 V OVLO) | Ext | $4.22 / $3.90 | 3 000 | $0.61 |
| TPS1HB08-Q1 | smart high-side | 40 V | 6.4–70 A adjustable | current limit, latch or auto-retry (LATCH pin) | none beyond ILIM | SNS | FLT | 8 mΩ | HTSSOP-16 | C3230075 | Ext | $1.76 | **1** | $0.61 |
| BTG7090-2EPL | PROFET Load Guard | 2.7–28 V | 0.38–4.34 A | current limit; "capacitive load switching" mode | CLS mode: IN driven at 22–38 kHz, max 25 ms | IS | IS | 90 mΩ | TSSOP-14-EP | C3232434 | Ext | $1.54 / $1.36 | 56 | $0.61 |
| VN7010AJ (ST) | smart high-side | not read | not read | not read | not read | MultiSense (not read) | not read | 10 mΩ (listing) | PowerSSO-16 | C2149959 | Ext | $0.92 / $0.91 | 2 340 | $0.61 |
| TPS2595x / TPS25940 / TPS25942 | eFuse | 2.7–18 V / **20 V** | 4–5.3 A | — | — | — | — | — | — | various | Ext | — | — | fails the 24.4 V clamp |
| TPS25985 | eFuse | 4.5–16 V / **20 V** | 80 A | — | — | — | — | 0.59 mΩ | — | C31786575 | Ext | — | 42 | fails the clamp |
| TPS1641x | eFuse | 4.5–40 V | 0.03–**1.8 A** | — | — | — | — | — | — | C7471768 | Ext | — | 1 388 | too small |
| NIS5420 / NIS5132 (onsemi), AOZ1398x (AOS), SGM25xx (SGMicro) | eFuse | not read | — | — | — | — | — | — | DFN | various | Ext | — | 0–101 | no usable stock |

Notes to the table:

- TPS259470L: VIN 2.7–23 V, 28 V abs max (p7–8, §6.1/6.3); IMAX 5.5 A at TJ ≤ 125 °C (p8); ILIM 0.5–6 A, ±10 % above 1 A (p1); active current limit, latch-off L / auto-retry A (p4, Device Comparison Table); RON 28.3 mΩ typ (p1), 45 mΩ max (`hw/calc/stepper.py`, p9 §6.5); GIMON 165–182–200 µA/A at 0.5 A (p10); RθJA 41.7 K/W (p8 §6.4); TSD 154 °C typ (p10); reverse current blocked under all conditions (p35, §7.3.7). [P]
- TPS1663: everything from SLVSET9G p1 and p7–10 (§6.1–6.6), p17–26 (§8.3–8.4). The PWP (HTSSOP-20) pinout exists for TPS16630 and TPS16637 (p5, Figures 5-2 and 5-3); RθJA 31.4 K/W (VQFN) and 32.2 K/W (PWP) (p7–8, §6.4). It has no reverse current blocking: it is a single hot-swap FET, and the datasheet describes none [I]. [P]
- TPS2663: SLVSE94G p1, p5, p7–9, p15, p18. The B-FET driver needs an external N-channel FET for reverse blocking (p1). [P]
- TPS25982: SLVSEI3D p1, p4 (variants: OVLO none/3.7/7.6/16.9 V; active current limiter vs circuit breaker), p7 (30 V abs max), p8 (VOVP(R) 16.32–17.31 V for TPS259827x), p8 (GIMON 238.6–253.4 µA/A). Its front page states a −15 °C to 125 °C junction range, which does not cover a cold night. Reading the L/O suffix as current limiter / circuit breaker follows the order of the comparison table [I]. [P]
- TPS1HB08-Q1: SLVSE16E p1 (current limit 6.4–70 A), p4 (LATCH pin sets latched or auto-retry), p21 (thermal shutdown and retry). [P]
- BTG7090-2EPL: Rev 1.04, 2022-09-20, p1–2 (adjustable current limitation 0.38–4.34 A, RDS(ON) 90 mΩ, capacitive load switching mode) and p20–21 (CLS entered with IN = fVIN(CLS)). The 22–38 kHz, 30–70 % duty and 25 ms limit come from the datasheet via the search summary; the table cells themselves were garbled in text extraction. [P]
- VN7010AJ: the ST datasheet download timed out twice, so no electrical figure is quoted. Only the listing data is given. It stays unevaluated (section 8).

## 4. Calculations per shortlisted part

Energy into the series FET while charging a capacitor from 0 V to VIN is ½CV², whatever the ramp: **0.299 J** for 2.2 mF and **0.064 J** for 470 µF at 16.5 V. Average FET power is ½ × VIN × I_inrush (TPS25947 Equation 15, p45; TPS1663 Equation 3, p18). [P]

The "TJ" column below uses the steady-state RθJA for a pulse of 0.1–1 s. That **overstates** the rise, because the real transient thermal impedance is lower [I]. It is used as a conservative screen; the datasheet plots of time-to-TSD against power are graphs and were not read numerically, except one point (below).

### 4.1 BTS7008-1EPP (reference)

| Load | I at 0.16 V/µs | I at 0.39 V/µs | vs 57 A | Result |
|---|---|---|---|---|
| 2.2 mF | 352 A | 858 A | 6–15× | latches, and would also drive the LM5069 into its 19–25 A limit |
| 470 µF | 75 A | 183 A | 1.3–3.2× | latches |

### 4.2 TPS259470L (dVdt)

Slew from the dVdt capacitor: CdVdt(pF) = 2000 / SR(V/ms) at IdVdt typ 2.21 µA (Equation 4, p30). SR scales with IdVdt, 0.81–3.82 µA (p11 §6.5, as used in `stepper.py`), so SR spans 0.37× to 1.73× of nominal [I]. For CdVdt > 10 nF TI recommends a 100 Ω series resistor (p30). Reference points: the worked example puts 1.69 W during a 20 ms ramp and reads more than 10 s to thermal shutdown from Figure 8-3 (p45 §8.2.2.3); `stepper.py` reads about 4 W → 100 ms from the same graph.

| CdVdt | Corner | Ramp to 16.5 V | I_inrush 2.2 mF | P_avg 2.2 mF | TJ screen | I_inrush 470 µF | P_avg 470 µF |
|---|---|---|---|---|---|---|---|
| 10 nF | max SR | 48 ms | 0.76 A | 6.3 W | fails (> 4 W/100 ms point) | 0.16 A | 1.34 W |
| 22 nF | max SR | 105 ms | 0.35 A | 2.85 W | under the 4 W/100 ms point; 169 °C steady-state screen | 0.07 A | 0.61 W |
| **47 nF** | max SR | **224 ms** | **0.16 A** | **1.33 W** | **106 °C screen; below the 1.69 W → > 10 s example** | 0.035 A | 0.29 W |
| 47 nF | typ | 388 ms | 0.09 A | 0.77 W | 82 °C | 0.02 A | 0.17 W |
| 47 nF | min SR | 1.06 s | 0.03 A | 0.28 W | 62 °C | 0.007 A | 0.06 W |

- **47 nF + 100 Ω** charges 2.2 mF in 0.22–1.06 s at ≤ 1.33 W, inside TI's own example operating point. The same value serves a 470 µF camera or hub with large margin, so one value fits every output [I].
- Inrush stays far below ILIM, so the current limit and ITIMER do not act during a pure capacitive start [I].
- Conduction (if it were the only switch): 5.5 A → 1.36 W, TJ 107 °C (> 100 °C, 0.8 × 125); 5.0 A → 97 °C; 3.3 A → 0.49 W, 70 °C. Against the BTS7008 at 5.5 A (0.48 W) that is +0.88 W in the box, about +3 K on PB-08 [I].

### 4.3 TPS16630 (dVdT + thermal regulation)

Ramp: tdVdT = 20.8 × 10³ × VIN × CdVdT (Equation 2, p17), so SR = 1 / (20.8 × 10³ × CdVdT), independent of VIN. Spread from I(dVdT) 1.775–2.225 µA and gain 23.5–26 V/V (p9): −17 % / +16 % [I].

| CdVdT | Corner | Ramp to 16.5 V | I_inrush 2.2 mF | P_avg | TJ screen (32.2 K/W) | 470 µF I / P |
|---|---|---|---|---|---|---|
| 100 nF | max SR | 30 ms | 1.22 A | 10.1 W | thermal regulation will act | 0.26 A / 2.2 W |
| 330 nF | max SR | 98 ms | 0.37 A | 3.06 W | 149 °C screen (may touch TJ_REG) | 0.08 A / 0.65 W |
| **680 nF** | max SR | **202 ms** | **0.18 A** | **1.48 W** | **98 °C, below TJ_REG min 136 °C** | 0.04 A / 0.32 W |
| 680 nF | min SR | 280 ms | 0.13 A | 1.07 W | 84 °C | 0.03 A / 0.23 W |

- TI's Figure 8-1 example (p18) is 1 000 µF at 24 V with 100 nF: 0.288 J in a 50 ms ramp, the same energy as 2.2 mF at 16.5 V in a quarter of our 680 nF ramp time [I].
- Even with a too-fast ramp the device does not latch. Thermal regulation holds TJ at 145 °C and limits the inrush for up to 1.1–1.5 s, then MODE decides latch or retry (p18 §8.3.1.1; p10). That is the property the user asked for.
- Conduction at 5.5 A: 1.36 W (45 mΩ, the 85 °C max) to 1.60 W (53 mΩ, full-range max), TJ 94–102 °C, again +0.9–1.1 W in the box [I].

### 4.4 Load drawn during the ramp (applies to every series switch)

A Host whose converter starts before its input is fully up adds its own current × (VIN − VOUT) to the FET. For a constant-current load from V_on, the extra energy is IL × (16.5 − V_on)² / (2 × SR) [I]:

| SR | 1 A from 9 V | 3 A from 9 V | 6.6 A from 4 V (the IP-06 model) |
|---|---|---|---|
| 74 V/s (47 nF on TPS25947 / 680 nF on TPS1663, fastest corner) | +0.38 J in 102 ms, peak 8 W | +1.15 J, peak 22 W | +7.0 J, peak 82 W; also above any 6 A ILIM |
| 346 V/s (10 nF on TPS25947) | +0.08 J in 22 ms | +0.24 J | +1.5 J |

- With a light start load (≤ 1 A) the 47 nF / 680 nF ramps stay workable.
- With the IP-06 worst case (6.6 A from 4 V) **no eFuse can start the Host**: it exceeds ILIM. The BTS7008 would carry it but latches on the capacitance. IP-06's `V_ON_LOAD` model therefore has to be replaced by a measured Host profile, whichever switch is chosen.

## 5. Reuse: one part for Host, camera and hub

- **TPS259470L is already placed four times** (stepper supply, servo, light, fan), so using it again adds no setup fee. Each added piece costs about $1.04–1.19. Stock is only 194 pieces (triage F already flags it). Seven per box × 5 boxes = 35 pieces. Switching every eFuse on the board to the A variant (2 841 in stock, firmware latches through EN as decided on #34) would keep one unique part and give a stock cushion.
- **As the sole switch**, the TPS259470L fits the two 3 A outputs electrically (3.3 A at TJ 70 °C), but each adds about 0.3 W at 3.3 A over the BTS7008 (0.49 vs 0.17 W). With the Host as well, the box gains about 1.5 W at the PB-08 design case, roughly 5 K. That does not fit the 50 °C budget.
- **As a parallel pre-charge path** (section 6) the same part serves all three outputs with no steady-state heat penalty. The parallel resistance is lower than the BTS7008 alone, so loss drops slightly [I]. The Dew Channels need nothing.
- **TPS16630 would replace the TPS259470L nowhere useful**: it is larger (HTSSOP-20), has no reverse blocking (the Servo/Light/Stepper sheets do not need it, but the OVLO and reverse-blocking checks there were done for the TPS25947), and costs more. Using it only on the Host is one more unique part.
- No part found replaces the BTS7008 one-for-one at 5 A with lower heat and a non-latching inrush, in stock at JLCPCB. TPS25982 has the RON (2.7 mΩ) but fails on stock, OVLO and temperature range.

## 6. Recommendation

### 6.1 Proposed: BTS7008 plus a TPS259470L pre-charge in parallel (Host first, 3 A outputs optional)

Topology [I], built on BTS7008 Rev 1.11 and TPS25947 SLVSFC9C:

```
+12V_IN --+-- U_BTS  BTS7008-1EPP (VS)  OUT --+-- OUT (J6)
          |                     ^ IN          |
          |                     | 10k (IN bias, today to +3V3)
          |                     +---- AUXOFF net, pulled up to +3V3
          |                                   |
          +-- U_EF  TPS259470L (IN)  OUT -----+
                 EN/UVLO: divider from IN (on with the rail), open-drain pull-down from MCU/expander
                 dVdt: 47 nF + 100 R      ILM: RILM to GND (+ ADC, optional)
                 AUXOFF (OD) -> the BTS7008 IN bias net      FLT (OD) -> expander
```

- **Power-up without MCU:** the rail rises (LM5069). Once IN passes UVP (2.44–2.64 V, p8) and EN/UVLO passes its divider threshold, the eFuse starts its dVdt ramp. `AUXOFF` stays low through the inrush and goes high only "when the FET gate voltage has reached the full overdrive" (p39 §7.3.10, Table 7-4). The 10 k bias then pulls the BTS7008 IN high, and it switches on with VS − VOUT ≈ I × RON, so its slew-limited turn-on moves almost no charge [I]. The Host is on at power-up as #33/#125 require.
- **LM5069 start gets easier:** the rail no longer charges the Host directly. The Host draws at most the eFuse inrush (≤ 0.16 A at 47 nF) plus whatever it draws during the ramp, after the hot-swap has finished. IP-06 and CTIMER can be re-checked downward [I].
- **Firmware re-power** (after a trip, STRICT2-03): EN low (eFuse off, AUXOFF low), BTS IN low; then EN high, wait for AUXOFF or ILM ≈ load, then IN high. Any output, any capacitance up to the ramp's thermal limit [I].
- **Sense:** when both are on, the eFuse carries about 24 % of the current (28.3 vs 8.8 mΩ typ) [I], so the BTS7008 IS reads low. Options: firmware drives IN high, then pulls the eFuse EN low (AUXOFF then falls, so the MCU must already hold IN), so the BTS7008 carries 100 % and today's SENSE calibration holds. Or sum IS and ILM in firmware.
- **Faults:** a short on OUT still latches the BTS7008 (57 A), and the eFuse limits and then latches (L) on thermal shutdown. AUXOFF stays high on load faults (Table 7-4), so the BTS7008 IN stays high until firmware clears it, as today.
- **Back-feed:** unchanged versus today. The BTS7008 conducts inverse current whether ON or OFF, the eFuse blocks its own path, and the LM74800 blocks the input connector.
- **Cost:** per output 1 × TPS259470L ($1.04–1.19) + about 5 Basic passives. Fee $0. Board area: one 2 × 2 mm QFN and its passives next to each BTS7008, a layout change on the Power Output sheet.

### 6.2 Alternative: TPS16630PWPR as the Host switch alone

Simplest to argue: a non-latching start "through thermal regulation", default-on via SHDN's internal pull-up (open-circuit 2.48–3.3 V, rising threshold 2 V, p9), and IMON scaled to the ADC (about 11.3 kΩ gives 3.0 V at 9 A). Costs: $0.61/box fee + $1.96–2.24, +0.9–1.1 W in the box at 5.5 A (PB-08 re-run, likely over 50 °C), no reverse blocking, and the SENSE/PO-04–PO-06 checks rewritten for IMON. A sense output is used instead of the BTS7008 IS fault-current signalling; FLT is the fault flag.

### 6.3 Discrete inrush stage on the BTS7008 (for comparison only)

A slew-controlled P-FET ahead of the BTS7008 (Miller RC plus an enable transistor) would also work, for example AON6403 (C2760089, 1 257 in stock, $0.64 at 30+, Extended → $0.61 fee). It adds a FET, about four passives, a second series resistance (more heat) and no current limit or fault flag; its SOA would have to be checked from a datasheet not read here. It loses to 6.1 on fee, heat and verification effort [I]. An NTC is no use: it is cold at every power-up but not after a firmware power-cycle.

### 6.4 Trade-offs

| | 6.1 parallel pre-charge | 6.2 TPS16630 alone | Status quo + 146 µF limit (B1 option b) |
|---|---|---|---|
| 2.2 mF Host at power-up | yes | yes | no, Host limited to ≈ 140 µF |
| Firmware re-power of large C | yes | yes | no |
| New unique parts / fee | 0 / $0 | 1 / $0.61 | 0 |
| Steady-state heat | ≈ today | +0.9–1.1 W (PB-08 fails, likely) | today |
| Current sense | today's IS path (eFuse off) | IMON, new calc | today |
| Parts per output | +1 IC, +~5 passives | swap 1 IC + passives | none |
| Risk | sequencing logic and stock of TPS259470L | heat | user-facing limit |

## 7. Open questions

1. **Host input current while its input ramps** (V_on and current). Decides the ramp time and whether any series switch can start it. Bench: the user's thin client on a lab supply ramped 0 → 16.5 V in 0.2 s, measure current. Same for the camera if possible.
2. **Camera and hub input capacitance:** the 470 µF case is an assumption. A datasheet or a measurement of the actual camera would close B2.
3. **AUXOFF during an inrush that ends in thermal shutdown:** Table 7-4 says AUXOFF is H on overtemperature, but does not say whether that holds when TSD happens *before* the inrush completes. If it can go high with VOUT low, the BTS7008 would turn on into a partly charged capacitor (and latch, which is safe but defeats the start). Ask TI or test.
4. **ILM pin loading:** the ILM pin must see < 50 pF (p35 note). The STM32 ADC sample capacitor and the trace must be checked if ILM goes to an ADC; a series resistor may be needed.
5. **TPS259470L stock (194):** decide whether to move every eFuse on the board to the A variant (2 841) in one step.
6. **ST VN7010AJ** (C2149959, 2 340 in stock, $0.91) was not evaluated because the ST datasheet could not be fetched. If the user wants a single smart-switch alternative with lower RON, read it next. Its current limit is high-current class [I], so it would still push the LM5069 into its limit on a 2.2 mF start.

## 8. Changes this would mean (not made)

For 6.1:

- **REQ-PO:** PO-03 wording (the channel now has a current-limited start path); new requirement "the channel SHALL start a load of up to 2.2 mF (Host) / X µF (3 A outputs) without latching, at power-up and at a firmware turn-on"; a requirement on the eFuse ramp energy vs its thermal shutdown; a firmware sequencing rule (EN → AUXOFF → IN → EN off); a parallel-current note for SENSE (PO-04).
- **REQ-IP:** IP-06 re-modelled (the Host no longer charges with the rail; LM5069 start sees the eFuse inrush), `V_ON_LOAD` replaced by the measured Host profile; CTIMER re-checked; open point 3 and the #124 text updated.
- **CONN open point 1 / user docs:** the Host capacitance statement now refers to the ramp limit; add a camera/hub capacitance limit if one remains.
- **hw/blocks/power_output.py:** add U_EF (TPS259470L), RILM, CdVdt 47 nF + 100 Ω, EN/UVLO divider, FLT and EN lines to the expander or MCU; IN bias goes to the AUXOFF net instead of `IN_BIAS`/+3V3 on the Host instance. Decide whether the 3 A instances also get it (one sheet for all, or a variant).
- **hw/calc/power_output.py:** ramp energy and thermal checks (this document's section 4.2), parallel current share, AUXOFF logic level.
- **hw/parts.toml:** quantity only (TPS259470L already listed); possibly the A-variant switch.
- **REQ-PB:** none for steady state; re-confirm PB-09 (rail sag on an output short) with the eFuse path.
- **Layout (#79/#108):** one more 2 × 2 mm QFN per pre-charged output near the BTS7008, on the 12 V spine.

For 6.2 instead: replace U1 on the Host instance only, a new IMON sense calc, PB-08 re-run with +1 W, ADR 0007 amendment (not all outputs on BTS7008), parts.toml entry with an alternative (TPS16630RGER C1850279 or TPS26632).

## 9. Not verified

- ST VN7010AJ: datasheet download timed out (twice); no figure quoted.
- LM73100 (C3210761): the TI PDF link returned an HTML page; not evaluated.
- TPS25947 Figure 6-36 / 8-3 and TPS1663 Figure 6-13 (time-to-thermal-shutdown curves) are graphs; only the worked-example point (1.69 W → > 10 s) and the repo's earlier graph reading (4 W → 100 ms) are used.
- The TJ screens use steady-state RθJA for 0.1–1 s pulses (conservative, inferred).
- BTG7090-2EPL CLS frequency, duty and 25 ms limit: read via a search summary of the datasheet; the PDF tables were garbled in text extraction. Nominal current was read as 2 A from a garbled table.
- TPS25982 L/O suffix meaning inferred from the table layout.
- TPS1663 recommended dVdT capacitance range: the cell was not legible in the text extraction; check that 680 nF is within it.
- Reverse current behaviour of the TPS1663 (body diode) is inferred from its single-FET architecture.
- Host, camera and hub load profiles: unknown (section 7).
- The parallel pre-charge scheme is my design proposal; neither TI nor Infineon describes it. It needs a bench test with a BTS7008 + TPS259470L, 2.2 mF and an electronic load.
- Onsemi, AOS and SGMicro parts were screened by JLCPCB stock only; their datasheets were not read.

## 10. Sources

Datasheets, all read 2026-10-28:

- Infineon BTS7008-1EPP Data Sheet Rev. 1.11, 2024-07-29: repo copy `hw/datasheets/infineon-bts7008-1epp-datasheet-en.pdf` [P]
- TI TPS25947 SLVSFC9C (Oct 2020, rev. May 2026): repo copy `hw/datasheets/ti-tps25947-datasheet.pdf`; https://www.ti.com/lit/ds/symlink/tps25947.pdf [P]
- TI TPS1663 SLVSET9G (Sep 2018, rev. Apr 2026): https://www.ti.com/lit/ds/symlink/tps1663.pdf [P]
- TI TPS2663 SLVSE94G (Sep 2018, rev. Jun 2024): https://www.ti.com/lit/ds/symlink/tps2663.pdf [P]
- TI TPS25982 SLVSEI3D (Oct 2018, rev. May 2026): https://www.ti.com/lit/ds/symlink/tps25982.pdf [P]
- TI TPS1HB08-Q1 SLVSE16E (May 2019, rev. Sep 2026): https://www.ti.com/lit/ds/symlink/tps1hb08-q1.pdf [P]
- TI TPS1641x SLVSGF4C (Jun 2022, rev. Jun 2026): https://www.ti.com/lit/ds/symlink/tps1641.pdf [P]
- TI TPS25940 SLVSCF3A (Jun 2014, rev. Mar 2015): https://www.ti.com/lit/ds/symlink/tps25940.pdf [P]
- TI TPS2595xx SLVSE57C (Jun 2017, rev. Apr 2018): https://www.ti.com/lit/ds/symlink/tps2595.pdf [P]
- TI TPS25985 SLVSGG3A (May 2022, rev. Sep 2022): https://www.ti.com/lit/ds/symlink/tps25985.pdf [P]
- Infineon BTG7090-2EPL Data Sheet Rev. 1.04, 2022-09-20: https://www.infineon.com/assets/row/public/documents/10/49/infineon-infineon-btg7090-2epl-ds-v01-02-en-datasheet-en.pdf?fileId=8ac78c8c7ddc01d7017e24481dab1851 [P]
- ST VN7010AJ: https://www.st.com/resource/en/datasheet/vn7010aj.pdf [P, not retrieved]

Price and stock: JLCPCB parts-library backend (`selectSmtComponentList`, the endpoint in `hw/tools/parts/jlc_stock.py`), read 2026-10-28. [L]

Project inputs: [REQ-PO](../requirements/REQ-PO-power-output.md), [REQ-IP](../requirements/REQ-IP-input-protection.md), [REQ-PB](../requirements/REQ-PB-power-budget.md), [CONN](../requirements/CONN-connector-list.md), `hw/calc/power_output.py`, `hw/calc/input_protection.py`, `hw/calc/stepper.py`, `hw/parts.toml`, [2026-10-27 triage A9](../reviews/2026-10-27-triage.md). The 2026-10-28 review files exist only in the main checkout (untracked) at the time of writing; the links assume they are committed next to the 2026-10-27 ones.

## 11. Low-loss protected switch for the 5 A Host Output: controller + external N-FET

Extension of this note, researched 2026-10-28. All datasheets were read on 2026-10-28. Tags as in the rest of the note: **[P]** primary (manufacturer datasheet), **[L]** JLCPCB parts backend (price and stock only, same endpoint as `hw/tools/parts/jlc_stock.py`, read 2026-10-28), **[I]** inferred by me. Page numbers are PDF pages. SOA values marked "graph" were read by eye from a datasheet plot.

Decided inputs (user, 2026-10-28): every switched output is a generic 12 V port for an unknown device. The port contract is rated current, a start into any load up to a stated input capacitance (target ≥ 2.2 mF), and per-port short/overcurrent protection. Auto-retry is preferred, and firmware can latch a port off. Dew Channels stay on the BTS7008. eFuse-only (TPS259470A) is acceptable on the 3 A ports. On the Host it breaks PB-08. A bare PMOS was rejected.

### 11.1 Summary

1. **Recommended Host switch: TI TPS48111LQDGXRQ1 (C17558994) driving an IPB017N10N5LF (C3289286, already on the board) through the 2.5 mΩ shunt that is already on the board (C48868281).** Path resistance hot is 4.9 mΩ: 0.13 W at 5 A and 0.16 W at 5.5 A, controller included, against 0.22–0.40 W for the BTS7008 and 0.71–1.13 W for eFuse-only. In the PB-08 design case the box drops from 49.60 °C to **48.50 °C**. [P] + [I]
2. What it provides [P] TPS4811-Q1 SLUSEE5E:
   - 3.5–80 V operation and 100 V abs max, so the 24.4 V clamp has a large margin.
   - Two-level protection: an overcurrent circuit breaker with a CTMR delay, plus a fast short-circuit turn-off in 1.16–1.6 µs.
   - Auto-retry after 32 CTMR cycles, or latch-off with one resistor.
   - IMON at ±2 % at 30 mV, and two open-drain flags: FLT_I for current, FLT_T for temperature through a remote MMBT3904.
   - INP is a 2 V logic input, so a pull-up to +3V3 turns the Host on at power-up without the MCU, and firmware latches it off by pulling INP low.
   - Stock is **10 000** at $2.27 (30+). It is one new unique Extended part, **$0.61/box**.
3. **2.2 mF start:**
   - Inrush is set by gate slew (R1 = 1 MΩ, C1 = 68 nF): about 0.25 A average and ≤ 0.47 A peak. The output reaches 16.5 V in 0.13–0.18 s.
   - Energy into the FET is 0.30 J. The peak at 16.5 V is 0.47 A against an IPB017N10N5LF DC SOA of about 14 A after TC derating, a ratio of 0.03.
   - The upstream LM5069 sees ≤ 0.5 A, after its own start, because the gate driver needs 0.12–0.22 s to enable. That removes the STRICT2-01 power-up problem (the Host no longer charges with the rail). [I]
4. **This is a circuit breaker, not a current limiter.** It does not regulate current or FET power during the ramp. A Host that draws current while its input rises dissipates (VIN − VOUT) × I in the FET; for the IP-06 worst case (6.6 A from 4 V) that is up to 82 W for about 0.1 s.
   - The IPB017N10N5LF (Linear FET) carries this with margin (ratio 0.37).
   - The IRFS7430 (also on the board) does not (ratio about 4). It also comes close to the limit when the port starts into a short.
   - **So the FET for the Host is the IPB017N10N5LF.** The IRFS7430 is enough for the 3 A ports. Small cheap OptiMOS parts (BSC014N04LS) fail even the plain capacitive start at 16.5 V. [P] graph + [I]
5. **3 A ports:** the same circuit with an IRFS7430 drops their heat from 0.24 W to 0.08 W. The box then reaches 47.93 °C, for about +$4.4–4.9/box against today.
   - eFuse-only on both 3 A ports together with the new Host switch gives **49.98 °C**: it passes PB-08 by 0.02 K, which is no margin.
   - The BTS7008 + TPS259470 pre-charge (section 6.1) keeps today's heat, giving 48.50 °C with the new Host, at no fee.
   - Recommendation: on the 3 A ports use the **same TPS48111L circuit with an IRFS7430** if one design is wanted on all three ports. Otherwise use the pre-charge scheme. Do not use eFuse-only on the 3 A ports unless PB-08 headroom is found elsewhere. [I]
6. **Second source:** TPS48110A, TPS12110A and TPS12111L share the 19-pin VSSOP pinout. They drop in with pin 2 tied to GND (OV on the -0 parts, INP_G on the -1 parts) and pin 11 left open (N.C. or G) [I, from the pin tables]. Their stock is only 9, 218 and 16. All four are TI.
7. **Reused board parts** (LM5069-2 per port, TPS2491) work, but at 50 mV current-sense level they need a 7.5 mΩ shunt. That is 9.9 mΩ in total, 0.30 W at 5.5 A. They also need a separate current-sense amplifier or the INA226, and their 9 V POR max sits on the 9 V rail minimum. They rank below the TPS48111L.
8. **Ruled out:**
   - LM73100: integrated, 28.4 mΩ, latch-off only, so no low-loss gain.
   - LM5060: latch-off only, VDS sensing with ±7 mV offset, no IMON.
   - TPS4810/TPS4800/TPS1210: no IMON. On the TPS4810 the short-circuit comparator is armed only after VGS > 5.47–8.33 V, so it is blind during a slow-gate start into a short.
   - TPS24700/TPS24710, LTC4380, LTC4231, LT4256, MAX5976, LTC4368: 0–100 pieces in stock and $5–15.
   - VN7010AJ: the datasheet still could not be retrieved.

### 11.2 Comparison

Price is the JLCPCB unit price at 10+ / 30+ [L]. "Ext parts" is the count of external parts per port, FET and shunt included [I]. Fee is per box if the part is new to the board.

| Part | Type | VIN op / abs max | Protection | Retry | Inrush | Sense out | Fault flag | Ext parts | LCSC | Class | Price 10+/30+ | Stock | Fee/box |
|---|---|---|---|---|---|---|---|---|---|---|---|---|---|
| **TPS48111L-Q1** | smart HS driver, ext. N-FET(s) | 3.5–80 V / 100 V | overcurrent breaker (IWRN, CTMR delay) + short-circuit 1.16–1.6 µs; remote OT 140–160 °C | OC/SC: auto-retry, 32 CTMR cycles (or latch with 100 k on TMR); OT: **latch** | gate slew R1/C1, or pre-charge FET on G | IMON, ±2 % at 30 mV, ±5 % at 6 mV | FLT_I, FLT_T (OD) | ≈ 17 | C17558994 | Ext | $2.53 / $2.27 | **10 000** | $0.61 |
| TPS48110A-Q1 | as above, OV pin, no G | 3.5–80 V / 100 V | as above, short-circuit 4–5 µs | OC/SC as above; OT auto-retry 512 ms | gate slew | IMON | FLT_I, FLT_T | ≈ 17 | C17556513 | Ext | $3.53 / $3.29 | 9 | $0.61 |
| TPS12110A-Q1 | as TPS48110 | 3.5–40 V / 45 V | as TPS48110 | as TPS48110 | gate slew | IMON | FLT_I, FLT_T | ≈ 17 | C17666597 | Ext | $3.72 / $3.49 | 218 | $0.61 |
| TPS12111L-Q1 | as TPS48111 | 3.5–40 V / 45 V | as TPS48111 | as TPS48111 | gate slew or pre-charge | IMON | FLT_I, FLT_T | ≈ 17 | C17347619 | Ext | $5.54 / $5.02 | 16 | $0.61 |
| TPS48100-Q1 | back-to-back HS driver | 3.5–95 V / 100 V | short-circuit only, 14.8–25.3 mV lowest threshold; armed after VGS > V(G1_GOOD) | auto-retry or latch | gate slew | **none** | FLT | ≈ 12 + amp | C43131316 | Ext | $2.95 / $2.74 | 1 165 | $0.61 (+ amp) |
| TPS48000-Q1 | HS driver | 3.5–95 V / 100 V | short-circuit (TMR delay), OV | auto-retry or latch | gate slew | none | FLT, FLT_GD | ≈ 12 + amp | C43131315 | Ext | $3.09 / $2.89 | 327 | $0.61 (+ amp) |
| TPS12100-Q1 | back-to-back HS driver | 3.5–40 V / 45 V | short-circuit | auto-retry or latch | gate slew | none | FLT | ≈ 12 + amp | C43131293 | Ext | $4.71 / $4.35 | 33 | $0.61 (+ amp) |
| **LM5069-2** (on board) | hot-swap | 9–80 V (POREN 8.4–9.0 V) / 100 V | **active current limit** VCL 48.5–61.5 mV + **power limit** + breaker VCB 80–130 mV, tCB 0.44–1.2 µs | auto-retry | power limit + fault timer | none (PGD) | PGD only | ≈ 13 + sense | C2653582 | Ext | $3.76 / $3.36 | 2 496 | $0 |
| TPS2491 | hot-swap | 9–80 V / 100 V | current limit 45–55 mV + power limit; fast pull-down at ≥ 200 mV | auto-retry, 0.5–1 % duty | power limit + timer | none | PG | ≈ 13 + sense | C273636 | Ext | $2.12 / $1.88 | 7 630 | $0.61 |
| TPS2490 | hot-swap | as TPS2491 | as TPS2491 | **latched** | as TPS2491 | none | PG | ≈ 13 + sense | C139631 | Ext | $3.94 / $3.63 | 2 891 | $0.61 |
| LM5060 | HS protection controller | 5.5–65 V / 75 V (VIN 75 V only when disabled) | VDS breaker, ISENSE 13.6–18 µA, offset ±7 mV | **latch only** (EN/UVLO/VIN toggle) | constant gate current 17–31 µA into gate C | none | nPGD | ≈ 8 + sense | C74456 | Ext | $1.45 / $1.28 | 3 890 | $0.61 |
| LM73100 | integrated ideal-diode eFuse | 2.7–23 V / 28 V | fast-trip | **latch-off** | dVdt | IMON ±15 % | PG | ≈ 6 | C3210761 | Ext | $1.68 / $1.56 | 5 237 | $0.61; RON 28.4 mΩ typ |
| TPS24700 / TPS24710 | hot-swap 2.5–18 V | not read | — | — | — | — | — | — | C2653566 / C2653581 | Ext | — | 4 / 0 | no stock |
| LTC4380 / LTC4231 / LT4256 / LTC4368 / MAX5976 | surge stopper / hot-swap | not read | — | — | — | — | — | — | various | Ext | $5–15 | 0–100 | no usable stock |
| BTS50010-1TAD | integrated PROFET, TO-263-7 | not read | — | — | — | — | — | — | C2150443 | Ext | $6.15 / $5.55 | 644 | price |
| VN7010AJ | smart HS | **not retrieved** | — | — | — | — | — | — | C2149959 | Ext | $0.92 / $0.91 | 2 340 | — |

FETs (all Extended):

| FET | Role | RDS(on) max 25 °C / × at 100 °C | SOA at 16 V, TC 25 °C (graph) | LCSC | Price 10+/30+ | Stock | Fee |
|---|---|---|---|---|---|---|---|
| IPB017N10N5LF (Linear FET) | Host | 1.7 mΩ / × 1.4 | 1 ms 79 A, 10 ms 41 A, DC ≈ 19 A | C3289286 | $4.27 / $3.83 | 683 | on board |
| IRFS7430-7P | 3 A ports | 0.75 mΩ / × 1.33 | 1 ms 40 A, 10 ms 2.4 A, DC ≈ 1.2 A | C500543 | $1.31 / $1.17 | 2 582 | on board |
| BSC014N04LS | not usable here | 1.4 mΩ at 10 V | 1 ms ≈ 3 A, 10 ms ≈ 0.7 A, DC ≈ 0.37 A | C2760081 | $0.66 / $0.59 | 6 017 | $0.61 |

Notes to the tables:

- TPS4811-Q1 SLUSEE5E (Jan 2022, rev. Apr 2026) [P]:
  - p1 features and description.
  - p4 Device Comparison Table: TPS48110 has OV, a 4 µs short-circuit response and OT auto-retry 512 ms; TPS48111 has the pre-charge driver, 1.2 µs and OT latch-off.
  - p5 pins: INP and INP_G have internal pull-downs.
  - p7 abs max: VS, CS± to GND 100 V; PU/PD/BST to SRC 16 V; EN/UVLO, INP 20 V; CS+ to CS− ±0.3 V; drain-side slew 60 V/µs; IMON 7.5 V.
  - p8 VS 3.5–80 V, I(Q) 613–700 µA, V(BST−SRC) 11–13 V, BST UVLO 7–8.1 V.
  - p9 IMON offset ±200 µV, gain error ±1.27 %; OCP 29.2–31.5 mV at RIWRN 39.7 k and 8–12 mV at 120 k; SCP 35–45 mV at 2.1 kΩ; TMR 73–91 µA, V(TMR_OC) 1.112–1.3 V; INP high ≤ 2 V; RθJA 87 K/W.
  - p10 tSC 1.16–1.6 µs (TPS48111), 4–5 µs (TPS48110); tOC 25–30 µs at CTMR 0.
  - p18 Equation 1: TDRV_EN = CBST × V(BST_UVLOR) / 100 µA.
  - p19–20 §8.3.2.1 gate slew, Equations 2–4.
  - p22–24 §8.3.3: Equation 6 RIWRN, Equations 7–9 (CTMR, tFLT, tRETRY = 22.7 × 10⁶ × CTMR), latch-off with 100 kΩ.
  - p23 Equation 11: RISCP = ISC × RSNS / 15.6 µA − 464 Ω.
  - p26 Equation 12: gain = 0.9 × RIMON / RSET.
- TPS1211-Q1 SLUSEQ9E (Jul 2022, rev. Apr 2025) [P]: p1, p3 comparison table, p5 (45 V abs max), p6–8 (same blocks and limits as TPS4811), p20–24. The TPS1211-Q1 states that IMON is off while PD is low (p24). That the TPS4811 behaves the same is assumed [I].
- TPS4810-Q1 SLUSEW1C (Jan 2024, rev. Jun 2026) [P]: p1 (no IMON); p8 V(SCP) 14.8–25.3 mV at 500 Ω; p7 V(G1_GOOD) 5.47–8.33 V; p18 §7.3.3, "SCP comparator output is monitored" only once G1PD–SRC exceeds V(G1_GOOD).
- TPS4800-Q1 SLUSEZ1B (Dec 2023, rev. Mar 2026) p1, p5–7 [P]. TPS1210-Q1 SLUSEZ2A (Oct 2023, rev. Dec 2024) p1 [P].
- TPS2490/91 SLVS503F (Nov 2003, rev. Feb 2020) [P]: p1; p5 (100 V abs max; VCC 9–80 V); p6 (VSENSE 45–55 mV, retry duty 0.5–1 %, gate 12–16 V).
- LM5060 SNVS628H (Oct 2009, rev. Dec 2019) [P]: p1 ("MOSFET latched off"); p4 (75 V abs max, note 3); p5 (ISENSE 13.6–18 µA, VOFFSET ±7 mV); p6 (IGATE 17–31 µA, EN high ≥ 2.0 V).
- LM5069 SNVS452G, repo copy `hw/datasheets/ti-lm5069-datasheet.pdf` [P]: p5 POREN 8.4–9.0 V; p6 VCB 80–130 mV, tCB 0.44–1.2 µs; the other limits as used in `hw/calc/input_protection.py:56-78`.
- LM73100 SNOSDC0A (Oct 2020, rev. Dec 2020) p1 [P]. TI's `lm73100.pdf` link returns 404; the document lives under `lm7310.pdf`.
- IPB017N10N5LF Rev 2.3, repo copy: p6 Diagram 3 (graph; the 1 ms and 10 ms readings are the ones in `input_protection.py:87-88`, the DC line, about 310 W at TC 25 °C, gives about 19 A at 16 V); Qg 195 nC typ; VGS(th) 2.5–4.1 V [P].
- IRFS7430-7PPbF datasheet 2014-11-06, repo copy: p5 Fig 10 (graph; 1 ms and 10 ms as in `input_protection.py:53-54`; DC at 16 V read as about 1.2 A, and about 6.7 A at 7.5 V) [P].
- BSC014N04LS Rev 2.9, 2024-05-11, p7 Diagram 3 (graph; lines steeper than constant power above about 2 V) [P].

### 11.3 Shortlist calculations, Host Output

Inputs: VIN max 16.5 V, C_host 2.2 mF, PB-08 design case Host at 5.5 A (slow trip), 3 A ports at 3.3 A and 2.04 A, box 3.4 K/W, base 49.60 °C (`hw/calc/power_budget.py`, run 2026-10-28). TC derating of SOA: (TJmax − 60 °C)/(TJmax − 25 °C), giving 0.72 (IPB, 150 °C) and 0.77 (IRFS, 175 °C), with the project's 0.8 ratio rule [I].

**Path resistance and loss**

| Switch | R hot | 5 A | 5.5 A (PB-08) | Δ vs BTS7008 at 5.5 A (0.484 W) | Box (PB-08) |
|---|---|---|---|---|---|
| BTS7008 (today) | 8.8 typ / 16 mΩ at 150 °C | 0.22–0.40 W | 0.484 W | — | 49.60 °C |
| TPS259470A only | 28–45 mΩ | 0.71–1.13 W | 1.36 W | +0.88 W | 52.58 °C (fails) |
| **TPS48111L + IPB017N10N5LF + 2.5 mΩ** | 2.51 + 2.38 = **4.89 mΩ** | **0.13 W** | **0.16 W** | **−0.33 W** | **48.50 °C** |
| TPS48111L + IRFS7430 + 2.5 mΩ | 2.51 + 1.00 = 3.51 mΩ | 0.10 W | 0.12 W | −0.37 W | 48.36 °C |
| TPS48111L + 2 × IRFS7430 back-to-back | 4.51 mΩ | 0.12 W | 0.15 W | −0.34 W | 48.46 °C |
| LM5069-2 + IPB017N10N5LF + 3 × 2.5 mΩ | 7.54 + 2.38 = 9.92 mΩ | 0.25 + 0.03 W | 0.33 W | −0.16 W | 49.07 °C |

Controller supply included: 700 µA × 16.5 V = 12 mW for the TPS48111L, and about 0.03 W for the LM5069 + INA226 [P] limits, [I] sum. Shunt at +0.5 %. RDS(on) at the 100 °C factor read from each FET's graph, as in `input_protection.py`. Against eFuse-only at 5 A the TPS48111L + IPB017N10N5LF saves 0.58–1.00 W (2.0–3.4 K) [I].

**Component values (proposal)** [I] from the equations above:

| Item | Value | Result |
|---|---|---|
| RSNS | 2.5 mΩ (C48868281, on board) | 12.5 mV at 5 A |
| RSET | 100 Ω | as in the datasheet test conditions |
| RIWRN | 51 kΩ (on board, C25794) | IOC = 11.9 × 100 / (51 k × 2.5 mΩ) = **9.3 A** (about ±10 % at 23 mV, interpolated between the 10 mV and 30 mV limits, so 8.4–10.3 A), above the 7.5 A / 10 ms firmware fast trip |
| CTMR | 68 nF | tOC = 1.2 × 68 nF / 82 µA ≈ 1.0 ms (0.83–1.21 ms); tRETRY = 22.7 × 10⁶ × 68 nF ≈ 1.5 s |
| RISCP | 2.0 kΩ (on board, C4109) | ISC = 15.6 µA × (2000 + 464) / 2.5 mΩ ≈ **15.4 A** (35–45 mV band at 2.1 kΩ: about 14–18 A) |
| RIMON | 15 kΩ (on board, C25756) | gain 0.9 × 15 k / 100 = 135; 5 A → 1.69 V, 9.3 A → 3.14 V. Error at 5 A about ±4.4 % (offset 1.6 %, gain 1.27 %, mirror 1 %, shunt 0.5 %), against ±4.3 % for kILIS today. IMON rises to its 6.5 V clamp in a short, so keep a series resistor and the 3.3 V zener of today's SENSE path |
| R1 / R2 / C1 | 1 MΩ (C26083) / 10 Ω / 68 nF | gate slew, below |
| CBST | 2.2 µF 50 V (C377773) | > Qg 0.195 µC + 10 × 68 nF = 0.88 µF, with margin for DC bias |
| VS capacitor | ≥ 22 nF | p3 Recommended Operating Conditions |
| EN/UVLO divider | about 7 V rising | on with the rail |
| INP | 100 kΩ to +3V3, OD pull-down from MCU/expander | on at power-up, firmware latch-off |
| DIODE | MMBT3904 (C20526, Basic) at the FET | OT 140–160 °C |
| INP_G (pin 2) | GND | G (pin 11) unused |

**2.2 mF start at 16.5 V (gate slew, Equation 3)** [P] equations, [I] numbers:

| | Value |
|---|---|
| I_inrush (average) | 0.63 × 12 V × 2.2 mF / (1 MΩ × 68 nF) = **0.245 A**. Spread ±19 % from V(BST−SRC) 11–13 V and C1 ±10 % gives 0.20–0.29 A. FET Ciss adds to C1 and slows the ramp |
| I_inrush (peak) | The gate charges along an RC curve, so the initial slope is the average / 0.63: **≤ 0.47 A** at VDS = 16.5 V |
| Charge time | 2.2 mF × 16.5 V / 0.245 A = **0.15 s** (0.13–0.18 s); 0.08 s at 9 V |
| FET energy | ½ C V² = **0.30 J**; average 2.0 W, peak 7.7 W |
| SOA, IPB017N10N5LF | 0.47 A against DC ≈ 19 A × 0.72 = 13.7 A, ratio **0.03** |
| SOA, IRFS7430 | 0.47 A against DC ≈ 1.2 A × 0.77 = 0.92 A, ratio **0.51** (passes) |
| SOA, BSC014N04LS | 0.47 A against DC ≈ 0.37 A × 0.77 = 0.28 A, ratio **1.7** (fails) |
| Upstream | ≤ 0.5 A ≪ LM5069 19–25 A. The Host starts after TDRV_EN = 2.2 µF × 7.0–8.1 V / 80–126 µA ≈ 0.12–0.22 s, after the LM5069 start (5.86 ms), so IP-06 no longer has to include the Host capacitance |
| Inrush vs IOC | 0.47 A ≪ 8.4 A, no trip |

Load drawn during the ramp (section 4.4 model, SR ≈ 110 V/s here):

| Case | Peak FET power / VDS | Energy | IPB017N10N5LF | IRFS7430 |
|---|---|---|---|---|
| 3 A from 9 V | 22.5 W at 7.5 V | 0.76 J | 3 A vs ≈ 41 A × 0.72, ratio 0.10 | 3 A vs ≈ 6.7 A × 0.77, ratio 0.58 |
| 6.6 A from 4 V (IP-06 model) | 82 W at 12.5 V | 4.6 J in about 0.11 s | 6.6 A vs ≈ 25 A × 0.72, ratio **0.37** | 6.6 A vs ≈ 2.1 A × 0.77, ratio **≈ 4, fails** |

Neither case trips IOC (6.6 A < 8.4 A). Unlike an eFuse, the start does not stall at ILIM. The MMBT3904 OT (140–160 °C) is the backstop for a load that draws heavily for longer [I].

**Short circuit** [I] unless marked:

| Case | Response | Peak current | FET stress |
|---|---|---|---|
| Hard short while on | ISC ≈ 15.4 A reached, PD sinks 4 A [P] within tSC 1.16–1.6 µs [P] | ISC + (V / L) × tSC ≈ 15 + 16.5 V / 1 µH × 1.6 µs ≈ **42 A** with 1 µH loop (≈ 69 A at 0.5 µH; 99 A / 180 A with the 5 µs TPS48110/TPS12110). BTS7008 today: 57–95 A | FET fully on during the event; inside the 100 µs SOA lines of both FETs |
| Start into a short | gate rises at about 0.18 V/ms; current climbs through IOC (CTMR starts) to ISC → off | ≤ 15–18 A | at 16.5 V for ≤ about 2 ms: IPB 1 ms 79 A / 10 ms 41 A × 0.72 → ratio ≤ 0.55, passes. IRFS 1 ms 40 A × 0.77 → ratio ≈ 0.5–0.8, depending on how many ms the gate needs (transfer curve not read). **Marginal**, which is why the Host gets the IPB |
| Persistent short, auto-retry | one attempt per ≈ 1.5 s | as above | duty ≈ 0.1 %, negligible average heat |

- Turning off 42 A in the output cable inductance drives OUT negative. The TPS4811 SRC tolerates −30 V [P, p7], but a Schottky from GND to OUT (for example SS34, C8678 on the board) should clamp it. The BTS7008 had an internal clamp [I].
- CS+ to CS− abs max is ±0.3 V. At 2.5 mΩ that is 120 A, above the peaks estimated here [I].
- The LM5069 breaker (VCB 80–130 mV / 2.5 mΩ = 32–52 A, tCB ≤ 1.2 µs) can still trip on the peak, as it can today with the BTS7008's 57–95 A. PB-09 must be re-run [I].

### 11.4 Extra parts per port and $/box

| Scheme (per port) | Parts | 10+ | 30+ | New unique fee |
|---|---|---|---|---|
| Today: BTS7008 | U + IS passives | $1.59 | $1.41 | — |
| BTS7008 + TPS259470L pre-charge (6.1) | + 1 eFuse + about 5 passives | $2.78 | $2.45 | $0 (L stock 194) |
| TPS259470A only | eFuse + passives | $1.07 | $0.95 | $0.61, or $0 if all eFuses move to A |
| **TPS48111L + IPB017N10N5LF + 2.5 mΩ** | IC $2.53/2.27, FET $4.27/3.83, shunt $0.18/0.14, MMBT3904 $0.01, about 12 Basic passives about $0.04 | **$7.03** | **$6.29** | **$0.61** (TPS48111L only) |
| TPS48111L + IRFS7430 + 2.5 mΩ | FET $1.31/1.17 | $4.07 | $3.63 | $0.61 |
| LM5069-2 + IPB017N10N5LF + 3 × 2.5 mΩ + INA226 | $3.76/3.36 + $4.27/3.83 + $0.53/0.42 + $0.54/0.46 | $9.13 | $8.10 | $0 |

Passive prices are taken as Basic-library 0402/0603 parts. Their classes are not checked [I].

Per box, all three switched outputs:

| Combination | 30+ … 10+ | Fee | Box, PB-08 |
|---|---|---|---|
| Today (3 × BTS7008) | $4.23 … 4.77 | — | 49.60 °C (and the Host latches on 2.2 mF) |
| Pre-charge on all three (6.1) | $7.35 … 8.34 | $0 | ≈ 49.60 °C |
| **Host TPS48111L + IPB; 3 A ports pre-charge** | $11.19 … 12.59 | $0.61 | **48.50 °C** |
| **Host TPS48111L + IPB; 3 A ports TPS48111L + IRFS7430** | $13.55 … 15.17 | $0.61 | **47.93 °C** |
| Host TPS48111L + IPB; 3 A ports eFuse-only | $8.19 … 9.17 | $0.61 (+$0.61 if A is a new part) | 49.98 °C (0.02 K margin) |
| Host eFuse-only | — | — | 52.58 °C, fails |

### 11.5 Recommendation, open questions, changes

**Host Output (J6):** TPS48111L-Q1 + IPB017N10N5LF + the 2.5 mΩ shunt, with gate-slew inrush and the values in 11.3.
- It is the only stocked candidate that meets every point of the brief at once: ≤ 10 mΩ, ≤ 0.25 W, 24.4 V, a fast per-port short trip with auto-retry, a ≥ 2.2 mF start, IMON to the ADC, a fault flag, 3.3 V enable, and power-up without the MCU.
- It costs one new unique part.
- Reverse current is as today. With one FET the body diode conducts back-feed to `+12V_IN`, and the LM74800 blocks it at the input. A second IRFS7430 back-to-back (common source, same gate drive) would block back-feed while the port is off, for +$1.17 and +1 mΩ. Not needed by the contract [I].

**3 A ports:** if one circuit on all three outputs is wanted, use the same controller with an IRFS7430 (+$4.4–4.9/box against today, 1.7 K cooler than today). Otherwise use the 6.1 pre-charge scheme. eFuse-only there is not advised: it leaves PB-08 at 49.98 °C.

**Open questions**
1. Host input current during its input ramp (section 7 q1): it no longer decides whether the Host can start, but it does decide the FET energy. Measure it.
2. Gate-slew accuracy: Ciss and BST droop make the 0.25 A estimate approximate. Bench test with 2.2 mF and an electronic load at 9 V and 16.5 V.
3. Start into a short with an IRFS7430 (3 A ports): depends on the transfer curve. Bench test, or use the IPB017N10N5LF everywhere (+$2.66 per port).
4. OT on the TPS48111L latches (L variant): firmware must toggle INP after FLT_T. Choose between that and grounding DIODE (no OT). The auto-retry OT part (TPS48110A) has 9 in stock.
5. The 60 V/µs drain-side slew abs max (p7): check the `+12V_IN` dV/dt when another output is shorted or the input is hot-plugged.
6. Whether IMON is off while PD is low on the TPS4811 (it is stated only for the TPS1211). Firmware should read IMON as 0 A while the port is off or tripped.
7. Board area: D2PAK-7 + 2512 + VSSOP-19 is larger than the TSDSO-14 of the BTS7008. Check against the #113 floorplan (Power Output block rect).
8. ST VN7010AJ still not evaluated: the download was refused this time. BTS50010-1TAD datasheet not read.
9. Chinese hot-swap controllers: the JLCPCB keyword search returns no hot-swap controllers, and SGM25701/SGM25705 are not listed. One clone of a board part exists: LM5069MMX-2 (TOKMAS) C52940995, $1.10, 1 946 in stock. Its provenance is unverified, so it is not recommended.

**Schematic / REQ changes (list only, not made)**
- REQ-PO:
  - New requirement for the generic-port contract: start ≥ 2.2 mF at 9–16.5 V without tripping, at power-up and at firmware turn-on. Host IOC 8.4–10.3 A / about 1 ms, ISC 14–18 A / ≤ 1.6 µs, auto-retry about 1.5 s.
  - PO-03 rewritten: the Host channel is no longer a BTS7008.
  - PO-04 to PO-06: the Host sense moves from IS/kILIS to IMON (gain 135, ±4.4 %).
  - The IS fault signalling is replaced by FLT_I/FLT_T.
  - Firmware latch-off through INP.
- REQ-IP: IP-06 re-modelled (the Host starts after TDRV_EN, not with the rail); `V_ON_LOAD` dropped from the start model; CTIMER re-check (could shrink); STRICT2-01/03 closure text.
- REQ-PB: PB-08 with the new Host loss (48.50 °C) and the chosen 3 A scheme; PB-09 re-run with a 42–99 A output short peak.
- ADR 0007 amendment: the Host Output is not on a BTS7008.
- `hw/blocks/power_output.py`: a Host variant with the TPS48111L, IPB017N10N5LF, shunt, RSET/RIMON/RIWRN/RISCP/CTMR/CBST/R1/R2/C1, EN divider, INP pull-up, MMBT3904, output Schottky, FLT_I/FLT_T to the expander, and IMON to today's Host SENSE ADC pin.
- `hw/calc/power_output.py`: gate-slew inrush, IOC/ISC windows, IMON scaling, FET SOA for the capacitive start, load-during-ramp and start-into-short cases; PB-08 inputs.
- `hw/parts.toml`: add TPS48111LQDGXRQ1 (C17558994) with alternative TPS12111LQDGXRQ1 (C17347619) or TPS48110AQDGXRQ1 (C17556513), noting the pin-2/pin-11 strapping; quantities for IPB017N10N5LF and the shunt.
- CONN / user docs: the Host port limit becomes "≥ 2.2 mF"; state the port contract.

### 11.6 Sources (all read 2026-10-28)

- TI TPS4811-Q1 SLUSEE5E (Jan 2022, rev. Apr 2026): https://www.ti.com/lit/ds/symlink/tps4811-q1.pdf [P]
- TI TPS1211-Q1 SLUSEQ9E (Jul 2022, rev. Apr 2025): https://www.ti.com/lit/ds/symlink/tps1211-q1.pdf [P]
- TI TPS4810-Q1 SLUSEW1C (Jan 2024, rev. Jun 2026): https://www.ti.com/lit/ds/symlink/tps4810-q1.pdf [P]
- TI TPS4800-Q1 SLUSEZ1B (Dec 2023, rev. Mar 2026): https://www.ti.com/lit/ds/symlink/tps4800-q1.pdf [P]
- TI TPS1210-Q1 SLUSEZ2A (Oct 2023, rev. Dec 2024): https://www.ti.com/lit/ds/symlink/tps1210-q1.pdf [P]
- TI TPS2490/TPS2491 SLVS503F (Nov 2003, rev. Feb 2020): https://www.ti.com/lit/ds/symlink/tps2490.pdf [P]
- TI LM5060 SNVS628H (Oct 2009, rev. Dec 2019): https://www.ti.com/lit/ds/symlink/lm5060.pdf [P]
- TI LM73100 SNOSDC0A (Oct 2020, rev. Dec 2020): https://www.ti.com/lit/ds/symlink/lm7310.pdf (the `lm73100.pdf` symlink and product page return 404) [P]
- TI LM5069 SNVS452G: repo copy `hw/datasheets/ti-lm5069-datasheet.pdf` [P]
- Infineon IPB017N10N5LF Rev 2.3: repo copy `hw/datasheets/infineon-ipb017n10n5lf-datasheet-en.pdf` [P]
- Infineon/IR IRFS7430-7PPbF, 2014-11-06: repo copy `hw/datasheets/infineon-irfs7430-7p-datasheet-en.pdf` [P]
- Infineon BSC014N04LS Rev 2.9, 2024-05-11: https://www.infineon.com/assets/row/public/documents/24/49/infineon-bsc014n04ls-datasheet-en.pdf [P]
- TI TPS12110/TPS48000 symlinks returned 404 (covered by the TPS1211-Q1 and TPS4800-Q1 family datasheets). TPS24700 downloaded but not read (no stock). ST VN7010AJ https://www.st.com/resource/en/datasheet/vn7010aj.pdf: not retrieved (timeout, and the retry was refused) [P, not retrieved]
- Price and stock: JLCPCB parts-library backend (`selectSmtComponentList`), read 2026-10-28 [L]
- Project inputs: `hw/calc/power_budget.py` (PB-08 design case, run 2026-10-28), `hw/calc/input_protection.py`, `hw/calc/power_output.py`, `hw/parts.toml`, [2026-10-28 strict review](../reviews/2026-10-28-strict.md) STRICT2-01/03, [2026-10-28 triage](../reviews/2026-10-28-triage.md) B1/B2

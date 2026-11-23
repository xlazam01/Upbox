---
status: accepted
---

# 12 V Flat Panel Port: STS3215 bus servo and a low-side LED current sink

The Flat Panel Port carries one 12 V rail for both the servo and the LED panel. The servo is the Feetech STS3215 12 V bus servo (ST-3215-C047) and nothing else. The light is an LED panel only, driven by a linear constant-current sink on the low side. This replaces the pinout and the drive choices of ADR 0004. Decided by MartinLaza on 2026-11-23, after the G2 schematic freeze (#128).

The port stays a 4-pin Micro-Fit 3.0 2×2, with new pin meanings:

| Pin | ADR 0004 | Now |
|---|---|---|
| 1 | GND | GND |
| 2 | Servo V+ (5 / 6 / 7.4 V) | +12 V, from one shared eFuse: servo supply and LED anode |
| 3 | Light+ (constant-current buck or PWM, high side) | LED− (cathode), into the low-side current sink |
| 4 | Servo signal (RC PWM or Feetech bus) | Feetech bus, half-duplex, 1 Mbit/s |

## Why

- **The servo knows where it is.** The STS3215 has a 12-bit magnetic encoder and reports position, load, voltage, current and temperature over the bus. After a power loss the cover position is known, and stall handling moves into the servo itself (over-current 2 A for 2 s, overload 80 % of stall for 2 s, over-temperature 70 °C, all adjustable). It gives about 30 kg·cm at 12 V. Source: Feetech ST-3215-C047 specification A/0 (`hw/datasheets/feetech-st3215-c047-datasheet.pdf`).
- **No servo buck.** At 12 V the servo runs straight from the input rail, so the TPS5430 buck, its inductor, catch diode, output capacitors and the voltage-select network go away.
- **No EL panels.** MartinLaza has seen poor regulation from EL panels, worst at low brightness. LED panels only.
- **A linear sink regulates well at the low end.** Flats are taken at about 1–10 % of a panel's full output, and PWM bands short flats (`docs/research/flat-panel-led-sizes-current.md`). A linear sink set by the 12-bit DAC has no ripple and about 37 µA steps at a 150 mA full scale.
- **Fewer cables.** The target build puts a Gemini Flatfield Panel Lite panel (5 V USB, under 5 W), with its own controller removed and a 5 V buck in its place, into the motorized cover. The whole cover then hangs on one 4-wire cable and appears as one device.

## Decided values

- **Servo voltage.** The STS3215 is rated for 4–14 V and switches its own output off above 14 V, recovering by itself. There is no absolute maximum in the specification. The shared eFuse OVLO sits at about 14.5 V as a backstop for real faults, so 13.8 V supplies stay supported. Between 14 and 14.5 V the servo's own protection holds it off.
- **One shared eFuse** feeds pin 2. Its limit covers the servo stall current (2.7 A ±10 %, so up to 3.0 A) plus the LED full scale. A servo stall trip therefore also puts the light out.
- **LED sink full scale: 150 mA.** It works with panels from 2.6 V (a 5 V USB panel's parallel LEDs, ~3 V) up to about 9.5 V (three white LEDs in series). The headroom at the 11 V rail minimum sets the top of that range.
- **Low-voltage panels get a 12 V → 5 V buck in the cover** (a small module such as an MP1584 or Mini-360, shielded, short leads). It feeds the LED anode from pin 2; the cathode still returns on pin 3. A 3 V panel at 150 mA then leaves about 2.4 V across the sink, about 0.4 W, against 2.09 W straight from the rail. The sink keeps the LED current clean even if the buck ripples at light load, and a buck that fails shorted only adds heat in the box, never LED current. Panels of about 7.5–9.5 V connect straight to pin 2.
- **Firmware caps the sink power.** The pin 3 voltage is the sink's headroom, so firmware limits the current to P_max / V_pin3 (P_max about 0.75 W, set in REQ-FP). A 3 V panel wired straight to 12 V without its buck still lights, dimmer (about 55 mA at 13.8 V), and the box stays cool.
- **Sink hardware rating:** it must survive a shorted panel or cable (2.48 W at 16.5 V and 150 mA) until firmware sees the pin 3 voltage and cuts it. The sink only runs while flats are being taken, which takes minutes, not the whole night.

## Considered options

- **Keep ADR 0004 (buck-fed 5–7.4 V servo, high-side LED driver):** supports RC servos and the owner's existing covers. Rejected: an RC servo has no position feedback, and the buck plus the LM3409 path cost board area, two inductors and fees.
- **Keep the Gemini controller in the cover:** needs a 5 V supply in the cover and its own USB or Wi-Fi link, which is one more device and one more cable. Rejected.
- **Low-side switching (buck) LED driver:** cooler at high current, but switching ripple, an inductor, and a weaker low end. Rejected for flats, which need low current and clean light.
- **PWM dimming:** bands flats shorter than about 1 s at 0.5–1 kHz. Rejected as the main mode.
- **A 5 V / 12 V LED supply switched in the box:** needs a 2×3 connector (the LED anode can no longer share pin 2 with the 12 V servo), a second buck and a selector. Rejected for the buck in the cover, which gets the same low heat with the 4-pin port and no new box parts.
- **A dropping resistor in the cover for 5 V panels:** passive, but it only halves the sink heat and wastes power. Rejected for the buck.
- **Separate eFuses for servo and LED:** keeps the light on during a servo fault, at the cost of one more eFuse. MartinLaza chose one shared eFuse.

## Consequences

- **Old covers are not compatible.** A cover with a 5–7.4 V servo on pin 2 is destroyed by 12 V. A cover wired with Light+ on pin 3 just stays dark. The user documentation must say so, or the connector changes.
- **RC PWM servos are no longer supported.** Firmware drives the Feetech bus only. ADR 0004's consequence that the position is Unknown after a power loss no longer applies, and neither does stall detection through the rail current.
- **REQ-FP is largely rewritten.** FP-02, FP-03 and FP-04 (buck settings, OVLO against the servo limit, the TPS5430 stage) go. FP-01, FP-05 to FP-09 and FP-11 to FP-13 change. `hw/calc/flat_panel.py`, the `servo_rail` and `light_output` sheets, REQ-PB and the layout follow.
- **Freed resources:** expander lines SEL_A, SEL_B, CC_EN and the second eFuse's EN/FLT; the LM3409 and the 15 µH inductor leave the BOM (two Extended setup fees).
- **The sink needs a pass device rated for linear operation** (DC safe operating area), with copper for a 2.5 W short until firmware cuts it, a low-offset op-amp so the current is still accurate near 1 mA, and a pin 3 voltage sense to an ADC input for the power cap and short detection.
- **The cover build documentation** must show the buck for 5 V panels and the direct wiring for 9 V strings.

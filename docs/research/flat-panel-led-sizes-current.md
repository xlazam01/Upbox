# Flat panel LED sizes, forward voltage and current: research

Input for the Flat Panel Port redesign: a 12 V rail on pin 2 (shared by a Feetech STS3215 servo and the panel anode) and a low-side linear constant-current sink on pin 3 (op-amp + N-FET + shunt, 12-bit DAC setpoint). The sink burns P = (Vrail − Vload − Vshunt) × I inside the box, so this note collects what real panels need: forward voltage, current, how dim they must go, and how they behave at low current. Terms follow `GLOSSARY.md` (Flat Panel Cover, Flat Panel Port, Light Output). EL panels are out of scope (dropped for poor regulation at low brightness) and appear only for comparison.

Researched 2026-11-23. Source tags: **[P]** primary (manufacturer page, manual or datasheet), **[D]** distributor or retailer listing, **[M]** a user's own measurement posted on a forum, **[F]** forum or blog report (anecdotal), **[I]** inferred or calculated by me, not stated by a source. Section 9 lists what could not be verified.

## 0. Summary for the reviewer

1. **Commercial panels are not loads for the sink.** Every commercial LED panel found (Pegasus FlatMaster, WandererCover V5, Deep Sky Dad FP2/FT2, PrimaLuceLab GIOTTO) has its own controller and expects a fixed supply: 5 V USB at 500 mA max (FlatMaster) [P], or 12 V with a 0.8 A to 3 A supply that also runs the motor and heater [P]/[D]. They belong on a Power Output or USB, not on pin 3. The exception is the **Lacerta FFB**: a plain 12 V LED box sold for an *external* dimmer (Lacerta's own dimmer runs 24 kHz PWM) [P]. Its current is not published.
2. **What the sink drives are "dumb" panels:** 12 V tracing pads with an external in-cable controller, Lacerta-style boxes, DIY 12 V strips and 3S strings, and gutted 5 V tracing pads.
3. **The one measured V-I curve** (an A2 12 V tracing pad, user measurement): no light below **7.8 V**, **0.03–0.13 A at 8–8.5 V = "good for flats"**, **1.22 A at 12 V** [M]. A second A2 12 V pad draws 0.9 A at 12 V and was "4× too bright"; the builder cut it to 0.28 A with a 10 Ω series resistor [F].
4. **Users run panels at a small fraction of full output:** 2.5–11 % of full current (A2 pad) [M], 1/80 of full brightness (5 V AGPtek pad) [F], software level 16–30 of 100 for LRGB flats on a FlatMaster 150 [F], and Lacerta sells its new boxes as "only 10 % as bright as usual" [P]. Commercial dimming ranges reach about 1 % of maximum (WandererCover V5: 2280 → 18 cd/m², 127:1) [D].
5. **Forward voltage window for a 12 V rail:** a mid-power 2835 white LED needs about 2.6 V to start, ~3.0 V at 15 mA and ~3.2 V at 60 mA [P, curve]. A **3S string is 7.8–9.9 V**; this matches the 7.8 V knee of the measured A2 pad, which suggests 3S strings with ballast resistors inside [I]. 4S (10.4–13.2 V) does not fit an 11 V rail.
6. **12 V strips with resistors** draw 1 A/m at 12 V (60 LEDs/m, 3 LEDs per 50 mm step), about 50 mA per 3S segment [P, per-segment I]. On a current sink they work: the sink sets the total current, and the strip settles at the voltage where its V-I curve gives that current.
7. **The sink's worst cases are a mid-scale current into a resistor panel and a short.** At a 13.8 V rail the A2 pad peaks at 2.5 W (0.86 A), and 5.4 W at full current from 16.5 V. A shorted panel at 16.5 V gives 16.4 V × I_max [I].
8. **Recommendation [I]:** full scale about **100 mA** (150 mA at most), Vf window **7.5–10.5 V**, with a firmware cap per panel. At 100 mA the worst case is 0.62 W at 13.8 V and 0.89 W at 16.5 V for a 7.5 V load, and 1.64 W into a short. This covers every measured flat-level setting (≤ 130 mA on the A2 pad). Narrowband flats get a longer exposure instead of more current; constant current does not band, so long flats are fine.
9. **5 V USB pads** run their LEDs in parallel at about 5 V (Huion strip fed straight from USB [F]). On the sink they work but waste 8.8 V × I. At flat-level currents (Covington's 1/80 setting is about 16 mA [I]) that is 0.18 W, which is fine. Above about 100 mA (0.87 W) it is not. Rewiring the edge strip into series groups is impractical. Remove the pad's controller and accept a low current cap, or replace the strip with a 12 V 3S strip.
10. **PWM evidence supports the linear sink:** FlatMaster flats band at 1–2.5 s [F]; a 490–500 Hz Arduino PWM bands below 1 s, and 20–65 kHz is clean down to 0.1 s [F]. PWM from an unregulated 12 V line also tracked rail sag into brightness drift [F]. A current sink avoids both, provided it keeps headroom.

## 1. Question and constraints

| Item | Value | Source |
|---|---|---|
| Pin 2 rail | 11–16.5 V, typically 12–13.8 V regulated; shared with an STS3215 12 V servo | design brief |
| Pin 3 | LED cathode into a low-side linear sink: op-amp + N-FET + shunt, 12-bit DAC setpoint | design brief |
| Sink loss | P = (Vrail − Vload − Vshunt) × I, all inside the sealed box | design brief |
| Box heat | Very little margin. PB-08 is about 49.6 °C of the 50 °C limit at the 2.8 W design case; box ≈ 3.4 K/W, so every extra watt costs about 3.4 K | [REQ-PB](../requirements/REQ-PB-power-budget.md), [capacitive-load research](capacitive-load-output-switch.md) |
| Today's Light Output (for comparison) | LM3409 buck up to 0.6–1.08 A for Vf 3–10 V, or ≥ 20 kHz PWM, 1 A rating | [REQ-FP](../requirements/REQ-FP-flat-panel.md) FP-08, FP-09 |

In this note **Vshunt = 0.1 V at the operating point** [I] and the reference rail is **13.8 V**.

## 2. Commercial astro flat panels

| Panel | Sizes | Supply, rated current | Light source | Dimming | How dim | Tag |
|---|---|---|---|---|---|---|
| **Pegasus FlatMaster 150L / 250L** (Wi-Fi) | 150 mm, 250 mm illuminated circle, 8 mm thick | **5 V USB, 500 mA max** (one USB cable, power and control) | "LED Light Panel (White)", slimline | 0–100 % in software, 5 levels on the button; profiles "High" and "Boost" | "can be dimmed to very low brightness" (no figure). INDI 0–15 is off, 16 is the lowest usable [F] | [P] manual 2-Oct-25; [F] AstroWorld test |
| **WandererCover V5 Basic** | 100–250 mm luminous diameter, 7 sizes | **12 V DC (14 V max), 0.8 A** (motorized: includes the motor) | "full-sized LED PCB" on the motor arm, i.e. direct backlit, not edge-lit | 255 levels | **2280 cd/m² max, 18 cd/m² min** (127:1) | [P] wandererastro.com (LED PCB); [D] Agena listing and manual (V, A, cd/m²) |
| WandererCover V4-EC | 80–380 mm | 12 V, 2 A supply; heater 3–9 W by size | LED | 255 levels; "PWM dimming frequency" boosted 100 % (no value) | not given | [D] Agena |
| **Deep Sky Dad FP2 PRO / XL, OFP2, FT2, WFT2** | effective LED dia. up to 169 mm (PRO), 235–305 mm (XL); FT260 230 mm | **12 V 3 A** supply requirement (includes motor and the LED-panel dew heater) | dimmable LED panel with heater behind it | **12-bit (0–4096)**, "automatic range calibration" | not given | [P] shop.deepskydad.com |
| **PrimaLuceLab GIOTTO** 120–560 | 120 to 560 mm | **12 V**, external supply **≥ 1 A**, 5.5/2.5 mm; or an EAGLE 3 A port | LED (ring, Wi-Fi) | 100 levels (GIOTTO 430 listing) | not given | [P] GIOTTO manual v1.0 2022; [D] OPT listing (levels) |
| **Lacerta FFB15plus / 20plus / 25plus / 30plus** | 180 / 233 / 283 / 354 mm | **12 V**, 5.5/2.1 mm, centre positive; current **not stated** | neutral white LED; "only 10 % as bright as usual" | **external**: optional 24 kHz PWM dimmer (dimmer rated 12 V, 3–4 A) or the Lacerta FBC controller | not given | [P] lacerta-optics.com; [D] astroshop (dimmer rating) |
| Artesky flat box 250 mm | 250 mm | **12 V, 1 A** | LED | not stated | not given | [D] Cloudbreak listing |
| Gemini SnapCap | up to 40 cm optics with a flat panel | not found; the cover is driven by a relay (two free contacts, 500 mA), PSU not included | LED panel option | not found | not found | [P] Gemini page via astrophotomag blog |
| Gemini Motorized FlatPanel Plus | 240, 255, 300, 330, 380 mm | **12 V DC required** for the LEDs and the cover motor; current **not stated** | LED, "high-brightness" | own controller; High/Low ranges 0–255; angle sensor, stall stop, auto-learned open/close limits; 12 V PWM heater output, 10 levels | not given | [P] geminiastro.cc/products/flat-panel-plus |
| Gemini FlatPanel Standard (motorless) | 75, 100, 130, 150, 190, 225 mm | **12 V DC required** to drive the LEDs (USB-C is data only); current **not stated** | LED | own controller (CH341 USB-serial); **two ranges, High and Low, each 0–255**, High for narrowband, Low for broadband; "flicker-free at all shutter speeds" | not given | [P] geminiastro.cc product page; downloads page has drivers/firmware but no manual |
| Gemini Flatfield Panel Lite v2 / Wi-Fi | 150, 190, 240, 300, 330, 400 mm | **5 V USB**, "less than 5 W at full brightness" | LED; panel on a 2-wire lead from the controller box (see the manual-panel photo) | own controller, High/Low ranges 0–255, IR, Wi-Fi; "flicker-free at all shutter speeds" | not given | [P] geminiastro.cc/products/flat-panel-lite |
| Gemini manual flat panel | not stated | **5 V USB** (USB-B on the controller board) | LED panel on a 2-wire lead (2-pin connector on the board) | own controller: ATmega328P, SOIC-8 + SOT-23 near low-value resistors (likely a current regulator), buzzer; part numbers not readable | not given | [F] board photo, Cloudy Nights topic 988079 (2025-12) |
| Optec / Alnitak Flip-Flat, Flat-Man | 170–195 mm lamp (Flip-Flat); XL-2 up to 17" | 5 V USB (Flip-Flat) | **EL** (out of scope) | 255 levels | AstroWorld calls it "a fairly dim panel"; red/NB flats need level 250 | [D] Cloudbreak; [F] AstroWorld |
| Gerd Neumann Aurora | to 420 mm | 12 V or 230 V inverter | **EL** (out of scope) | ND films only | fixed | [F] AstroWorld |
| ZWO, Spike-a | — | no flat panel product or specification found | — | — | — | — |

Findings:
- **None publishes LED string data** (count, series/parallel, Vf, LED current). No teardown of a commercial panel was found.
- Every motorized or "smart" panel carries a microcontroller, a motor and often a heater behind the LED board. Its rated current is a **supply** rating, not an LED current. These panels expect a stiff 12 V (or 5 V) and do their own dimming, so **they cannot be fed through a current sink on pin 3**. A Flat Panel Port user with one of them would power it from a Power Output (12 V) or a USB port and control it over USB/ASCOM. [I]
- The FlatMaster's whole power budget is **≤ 2.5 W** (5 V × 500 mA, Wi-Fi included) for a 250 mm panel [P]. That bounds what a 150–250 mm panel needs at full brightness, and it shows that "10× too bright" is normal at that output.
- Lacerta is the only maker that sells a **"dumb" 12 V box with external dimming**. It is the closest commercial match to the UpBox Light Output.

## 3. Tracing / drawing light pads used as flat panels

### 3.1 What they are

| Pad | Size | Supply | Power / current | Construction | Tag |
|---|---|---|---|---|---|
| Generic A4 USB pads (LitEnergy and similar) | A4, 3–5 mm thick | **5 V** micro-USB / USB-C | listings **1.5–4.5 W** (0.3–0.9 A at 5 V) | LED; thickness suggests edge-lit | [D] Amazon and others |
| Huion LB4 | 320 × 228 mm active area | 5 V USB / Li battery | listings disagree: 1 W or 3 W; 576 cd/m² | edge-lit: an **LED strip around the perimeter**, a small control board under the button | [D] PB Tech, vali.bg; [F] iFixit (strip) |
| Huion L4S | A4 | 5 V | 1 W typical (one listing 3 W) | LED | [D] |
| Generic pad (EEVblog, Krotow) | — | — | — | "perpendicularly mounted white LEDs around frame inside rim", matte mirror film below, matte glass above; driver and switch in the frame | [F] |
| **A2 pad with in-cable controller** (Midnight Dan's) | 18 × 24 in (A2) | **12 V DC** straight to the panel; dimmer and switch are in the cable | **1.22 A at 12 V** | see the measured curve below | [M] Cloudy Nights 737595 |
| A2 12 V pad (Flat Maestro, Chris Woodhouse) | A2 | 12 V | **0.9 A at 12 V**; 0.28 A with an added 10 Ω 2 W series resistor | external in-line controller, discarded | [F] Flat Maestro readme 2023 |
| AGPtek A4 pad (Michael Covington) | A4 | 5 V USB | not given | internal controller with touch dimmer | [F] Cloudy Nights 889445 |

The A3/A4 pads run from 5 V. The A2 ones with an in-cable controller run from 12 V [F] (TelescopeGreg, Midnight Dan in 737595).

### 3.2 Internal LED arrangement

- **5 V pads:** one edge strip, fed **directly from 5 V**. One iFixit user bypassed the USB-C input and soldered 5 V USB straight to the LED strip, and it lit [F]. A strip that lights from 5 V has its LEDs **in parallel** (1S per branch, each with a resistor or sharing one) [I]. The stock board is "really only a way to control PWM and deal with the capacitive touch pad" [F] (user italic, CN 889445). No pad teardown found gives an LED count or resistor values.
- **12 V pads:** the measured A2 curve (below) starts conducting at 7.8 V and rises roughly linearly (≈ 0.29 A/V) to 12 V. That is the signature of **3S white LED groups with series ballast resistors**: 3 × 2.6 V knee = 7.8 V, plus a resistive slope [I]. The Flat Maestro A2 pad fits the same model: 10 Ω dropping 2.8 V at 0.28 A puts the panel at 9.2 V, close to the 0.36 A the Midnight Dan curve gives at 9.2 V [I].

### 3.3 Measured V-I curve of a 12 V A2 pad [M]

Read from the chart posted by Midnight Dan, Cloudy Nights 737595, 2020-11-01 (his brightness labels, dark observatory):

| Panel voltage | Current | His label |
|---|---|---|
| < 7.8 V | 0 | no light |
| 7.8–8.0 V | 0–0.03 A | dim |
| **8.0–8.5 V** | **0.03–0.13 A** | **good for flats** |
| 8.5–9.0 V | 0.13–0.27 A | somewhat bright |
| 9.0–9.6 V | 0.27–0.47 A | bright |
| 9.6–11 V | 0.47–0.90 A | very bright |
| 12 V | 1.22 A | extremely bright, room lighting |

He runs it at a fixed **8 V** from a regulated Pegasus DSLR output. He also reports that the dew-heater PWM output gave finer control but **visible brightness drift**, because the PWM pulses carry the unregulated 12 V line, which sags as other loads (a DewBuster) switch [F].

### 3.4 Dimming and flicker in practice

- PWM dimming bands against CMOS rolling shutters when the exposure is short. The common advice is exposures of ≥ 1 s, or running the pad at full brightness with paper, muslin, T-shirts or ND film over it [F] (CN 612589, SGL 429011/395266 search excerpts).
- FlatMaster 150: severe banding at 1 s in every frame and sometimes at 2.5 s. Even 10-frame stacks at 2.5 s still banded [F] (AstroWorld "Flat panels compared").
- Generic A4 LightPad on its manual 3 levels: banding only at 0.01 s, none at ≥ 0.1 s [F] (AstroWorld).
- Arduino default PWM (490 Hz Uno, ~790 Hz XIAO): horizontal lines in flats under 1 s. At **20 kHz**, flats down to **0.1 s** are clean [F] (jlecomte/ascom-flat-panel). Flat Maestro: ~500 Hz gives "severe banding" below 1 s, so it runs at 62.5 kHz [F].
- One user saw a pad light up rows in sequence (raster-like) when dimmed: unusable [F] (CN search excerpt).
- **Driving a 5 V pad below 5 V works as a dimmer:** 2.55 V instead of 5.0 V gave **1/80 of full brightness**, "even lower than the dimmer will take it", with the controls still working. A **150 Ω 1/4 W resistor** in series with the 5 V input does the same [F] (Covington, CN 889445). That puts the pad current near (5 − 2.55) / 150 ≈ **16 mA** [I].
- A 12 V in-cable pad on an adjustable 0–12 V supply "dropped off to zero below something like 3 or 4 volts" [F] (Midnight Dan, CN 889445). This conflicts with his own 7.8 V measurement on the A2 pad, so it is probably a different, smaller pad.

### 3.5 DIY mods seen

| Mod | Drive | Source |
|---|---|---|
| Rip out the pad controller; Arduino (Alnitak emulation) PWMs a MOSFET that switches the 5 V strip | PWM, 5 V | [F] CN 889445 |
| A2 12 V pad: Arduino Nano + IRF740 low-side at 62.5 kHz, plus a 10 Ω 2 W series resistor (0.9 → 0.28 A) | PWM, 12 V | [F] Flat Maestro readme |
| 12 V natural-white strip, MINI360 buck set to ~8.5 V (from a 12.8–13.4 V battery), IRF520N + XIAO at 20 kHz | PWM, reduced V | [F] jlecomte/ascom-flat-panel |
| Constant-current sinks per strand (TI TLC5917, 8 ch) with PWM on OE (~1 kHz, Timer 0 /64), Bivar 6000 K LEDs | CC + PWM | [P] rsteiling/FlatPanelDriver (code and BOM read) |
| Dimmer chip disabled with one wire, panel then driven by an OnStep PWM output | PWM | [F] CN 737595 |
| Raspberry Pi hardware PWM + transistor, pad regulator bypassed | PWM | [F] CN 612589 |
| Pad on a 12 V input with a series rheostat (~50 Ω, 5 W) | resistive | [F] CN 889445 |

No DIY build found uses a **linear** constant-current sink with a DAC on a tracing pad. The nearest reference design is Microchip's PIC18F16Q41 linear LED regulator (on-chip op-amp + DAC driving a low-side MOSFET), which is the same topology as the UpBox sink [P, repo description only].

The rsteiling README gives the reason for per-strand constant current: driving strands "across a resistor is flatly insufficient", because LED and resistor tolerances spread the brightness [P].

## 4. LED strings that fit a 12 V rail

### 4.1 Mid-power white LED (2835)

Lumileds 2835R 3 V (L128-xx80RA35000H1) [P]:
- Vf 2.6 / 3.0 V at IF = 60 mA (the table gives two values without a clear column; ±0.05 V measurement tolerance). Absolute maximum IF 300 mA, Pd 900 mW.
- From the I-V curve (read from the plot): conduction starts at about **2.6 V**, **15 mA at ~3.0 V**, **60 mA at ~3.2 V**, about 85 mA at 3.27 V.
- Relative intensity vs current is close to linear and slightly concave: about 0.33 at 15 mA, 1.0 at 60 mA and 1.3 at 90 mA. It is more efficient at low current, so the light keeps falling with current down to the bottom of the plot.

A second Lumileds-labelled 2835 sheet gives Vf 2.8–3.3 V at 60 mA (search excerpt, not opened) [D].

**3S string [I]:** 7.8 V knee, ~9.0 V at 15 mA, ~9.6 V typ at 60 mA, up to ~9.9 V on a high Vf bin. White InGaN LEDs gain roughly 2 mV/K per die when cold [I, typical value, not from these datasheets], so about +0.2 V for a 3S string at −10 °C. **4S** needs 10.4–13.2 V and does not fit the 11 V rail minimum.

### 4.2 12 V LED strip with resistors

LEDYI 2835 60 LEDs/m [P]: DC 12 V, **1 A/m, 12 W/m**, 3 LEDs per 50 mm step at 12 V (6 per 100 mm at 24 V), 1138 lm/m at 6000 K. With 20 steps per metre that is **~50 mA per 3S segment** [I]. The resistor per segment is not given. From (12 − 9.6) V / 50 mA it is about **48 Ω**, dropping 2.4 V and 0.12 W [I].

Edge-lit sizing example [I]: a 150 mm round panel has a 0.47 m circumference, about 9–10 segments, so **~0.45–0.5 A at 12 V**. A 250 mm panel is ~0.8 A. Both are far above the flat-level current (section 5).

### 4.3 What happens when a current sink drives them [I]

- **Single 3S string, no resistor:** the ideal load. The sink sets I, the string takes Vf(I) ≈ 7.8–9.9 V, and the sink takes the rest.
- **Strip or pad with parallel 3S + resistor segments:** the sink sets the **total** current. The panel voltage settles where its summed V-I curve (section 3.3) gives that current. Each segment's share is set by its resistor *and* its Vf. At rated current the resistor drop (≈ 2.4 V) swamps the Vf spread (about ±0.15 V per string), so the segments share well. At flat-level currents (1–5 mA per segment) the resistor drop is only 0.05–0.25 V, comparable to the Vf spread, so **segment-to-segment brightness spreads more at low current**. This is the same effect a voltage dimmer (Midnight Dan at 8 V) has. He reports the panel "visually appears very uniform" at 8 V [F]. The light guide and diffuser average the edge segments, but this needs a bench check with a flat (section 8).
- **Brightness vs supply:** a voltage-driven resistor panel changes current steeply with voltage (0.29 A/V on the A2 pad, ≈ 3–4 % per 10 mV near 8 V [I]). That is why voltage dimming drifts with rail sag and temperature. A current sink fixes the current, so it rejects rail changes as long as Vrail − Vpanel − Vshunt stays above the FET and op-amp headroom [I].
- **Temperature:** at a fixed current, Vf falls as the LEDs warm, so the sink absorbs it. Light per mA also drifts with temperature, but much less than with voltage drive [I].

## 5. Brightness actually needed

| Evidence | What it says | Tag |
|---|---|---|
| A2 12 V pad, measured | flats at **0.03–0.13 A of 1.22 A** = 2.5–11 % of full current | [M] |
| Flat Maestro A2 pad | 0.9 A "quite bright", needed **4× less**; runs at 0.28 A with 10 Ω, then PWM on top | [F] |
| AGPtek A4 5 V pad | wanted **1/80 of full brightness**, below the pad's own minimum; also uses ND filters | [F] |
| FlatMaster 150 (2.5 s flats, ASI camera) | software level **16–30 of 100** for L, R, G, B; 40–100 for Ha/OIII/SII | [F] AstroWorld |
| Alnitak Flip-Flat (EL, for contrast) | L at level 22–45; red and NB need **250 (max)** with 3–10 s | [F] AstroWorld |
| Generic A4 LightPad | needed **3 sheets of 80 g paper**; then L 0.12–0.4 s, R 1.5–5 s, NB 1.7–8 s | [F] AstroWorld |
| Lacerta FFB | new boxes "only 10 % as bright as usual" | [P] |
| WandererCover V5 | range 2280 → 18 cd/m² (127:1) | [D] |
| Pad on lowest of 3 fixed steps | still needs a T-shirt for LRGB; NB uncovered | [F] CN 612589 |
| ASI1600MC, A4 pad + muslin, lowest step | 0.03 s for 16 000 ADU at unity gain: too bright | [F] CN 612589 |
| Typical exposure in use | "a few seconds"; 2–6 s in SGP for all filters; ≥ 1 s to average PWM; ASI1600 advice: avoid < 0.5 s | [F] CN 889445, 612589 |

Reading [I]:
- For broadband flats, a dumb panel sized for its scope runs at **about 1–10 % of its full-power current**, which is **1–130 mA** on the panels measured here.
- Narrowband needs about 5–30× more light. With constant current there is no PWM banding, so the extra can come from a longer exposure (5–30 s is routine) instead of a higher sink current.
- The low end matters more than the top. Users dim *below* the panel's own minimum (paper, ND, 1/80). A sink that resolves about **0.5–1 mA** with good repeatability covers the dimmest case found (≈ 16 mA on a 5 V pad; ~30 mA at the "dim" edge of the A2 pad).
- **Minimum-current linearity [I]:** InGaN white LEDs keep emitting roughly in proportion to current down to the mA range and below (the Lumileds curve is near-linear from zero). The low-end limits come from the sink, not the LED: op-amp offset over the shunt (1 mV over 1 Ω is 1 mA of error) and the DAC LSB (100 mA / 4096 = 24 µA). A low-offset (≤ 100 µV) or zero-drift op-amp, or a larger shunt, keeps 1 mA within about 10 %.

## 6. Summary table

Sink loss P = (Vrail − Vload − 0.1 V) × I at **Vrail = 13.8 V**. The 16.5 V column is the rail maximum. "Vload" is the panel's voltage at that current. Every P is **[I]** (calculated); the V and I inputs carry their own tags.

| Panel / size | Vload (Vf or supply) | Current at max | Tag (V, I) | P at max, 13.8 V | Worst P over the range, 13.8 V | P at max, 16.5 V | Flat-level point and P (13.8 V) |
|---|---|---|---|---|---|---|---|
| Single 3S 2835 string | 9.6 V typ (7.8 knee, 9.9 high bin) | 60 mA | [P] curve, [I] 3S | 0.25 W | 0.25 W | 0.41 W | 15 mA at ~9.0 V: 0.07 W |
| 12 V strip, 0.5 m (≈ 150 mm edge ring), 10 × 3S + R | 12 V | ~0.5 A | [P] 1 A/m, [I] length | 0.85 W | **1.04 W** at 0.35 A | 2.20 W | ~25 mA: < 0.15 W |
| A2 12 V pad (Midnight Dan) | 12 V (7.8 V knee, ≈ 3.45 Ω slope) | 1.22 A | **[M]** | 2.07 W | **2.52 W** at 0.86 A | **5.37 W** | 0.03–0.13 A at 8.0–8.5 V: **0.17–0.68 W** |
| A2 12 V pad (Flat Maestro) | 12 V; 9.2 V at 0.28 A | 0.9 A | [F] | 1.53 W [I] | — | — | 0.28 A at 9.2 V: 1.26 W |
| A4 5 V USB pad, LEDs parallel | ~5 V | 0.3–0.9 A (1.5–4.5 W listed) | [D] | 2.6–7.8 W | same | 3.4–10.3 W | ~16 mA at ~2.55 V (1/80): **0.18 W** |
| Pegasus FlatMaster 150L/250L | 5 V USB (whole device) | ≤ 0.5 A | [P] | (4.35 W if its LEDs were sunk at 5 V) | — | — | **not a sink load** (own controller) |
| WandererCover V5 Basic | 12 V (14 V max) supply | 0.8 A incl. motor | [D] | — | — | — | **not a sink load** |
| Deep Sky Dad FP2 PRO / XL | 12 V supply | 3 A PSU (motor + heater) | [P] | — | — | — | **not a sink load** |
| PrimaLuceLab GIOTTO | 12 V supply | ≥ 1 A PSU | [P] | — | — | — | **not a sink load** |
| Artesky flat box 250 | 12 V | 1 A | [D] | (≤ 1.7 W if it is a resistor panel) | — | — | unknown, controller not documented |
| Lacerta FFB 15–30plus | 12 V, dumb, external dimmer | not published | [P] | unknown | unknown | unknown | unknown (bench measure) |
| **Shorted panel or cable** | 0 V | = sink setpoint | [I] | 13.7 V × I | — | 16.4 V × I | at 100 mA: 1.37 W / **1.64 W** |

## 7. Implications for the UpBox sink [I]

1. **Scope the Light Output to dumb panels.** These are 3S strings, 12 V resistor strips, 12 V pads with an external controller, Lacerta-style boxes and gutted 5 V pads. Commercial smart panels (Pegasus, Wanderer, DSD, GIOTTO) have their own MCU, motor and heater, and need a stiff 12 V or 5 V. Document that they go on a Power Output or USB, not pin 3. Feeding one through a sink would brown out its controller.
2. **Full-scale current: ~100 mA, 150 mA at most, with a firmware cap per panel.**
   - 100 mA covers every measured flat-level point: ≤ 130 mA on the A2 pad, which is borderline, but that panel is over-sized for most scopes, and ~16 mA on a 5 V pad at 1/80.
   - Worst case at 100 mA: 0.62 W (7.5 V load, 13.8 V), 0.89 W (7.5 V, 16.5 V), 0.87 W (5 V pad, 13.8 V), 1.14 W (5 V pad, 16.5 V), and **1.64 W into a short at 16.5 V**.
   - At 150 mA: 0.93 W / 1.33 W / 1.31 W / 1.71 W / 2.46 W.
   - At 200 mA (1.24 / 1.78 / 1.74 / 2.28 / 3.28 W) the box margin is gone.
   - A full-power room-light mode (1.2 A) is not a flat-frame need. It would cost 2.5–5.4 W in a linear sink.
3. **Short and low-Vf protection.** The design case for the FET and the box is the short, not the panel. Measure the sink's drain node (pin 3 voltage) with the ADC. If Vrail − Vpin3 is below about 5 V with the setpoint above a few mA (that is, Vload < 5 V), firmware should clamp the current to the 5 V-pad cap, or trip on a near-short. Alternatively, size the shunt and FET for the short at the chosen I_max.
4. **Vf window: 7.5–10.5 V at the operating current** for full performance. Headroom budget at 11 V rail minimum: 0.1 V shunt + ~0.3 V FET/op-amp leaves 10.6 V for the load. A 3S high bin at −10 °C (~10.1 V) fits. **4S strings do not fit.** Loads below 7.5 V (2S, 5 V pads) work but are capped as in point 3. A 12 V resistor strip "rated 12 V" never reaches its rated current on an 11–12 V rail, which does not matter at flat-level currents.
5. **5 V USB pads:** rewiring the edge strip into series groups means cutting the flex strip into 3-LED pieces and jumpering them, which is fiddly and uneven. The recommended path is:
   - remove the pad's controller,
   - solder pin 2/3 leads to the strip's 5 V/GND pads,
   - let firmware cap the current at the 5 V-pad limit (≤ 50–100 mA, 0.4–0.9 W at 13.8 V).

   Builders who want a brighter or larger panel should fit a 12 V 3S strip instead.
6. **Low-end accuracy:** pick a low-offset op-amp and a shunt that puts ≥ 50–100 mV across it at full scale. At 100 mA full scale a 1 Ω shunt drops 0.1 V and 10 mW, and 1 mA reads 1 mV, so the op-amp offset must be ≪ 1 mV. Two shunt ranges (FET-switched) are an option if 0.1 mA steps matter. Keep the DAC → current map in firmware as a per-panel table, as NINA's flat wizard adjusts brightness anyway.
7. **No PWM on the sink.** All the banding reports come from PWM at 0.5–1 kHz, and even commercial PWM panels band at 1–2.5 s. A linear sink is flicker-free by construction. Keep the setpoint filter's ripple well below 1 % at the low end.
8. **Rail sharing with the STS3215:** servo current steps sag pin 2. A current sink rejects that as long as headroom remains (point 4), which is the advantage over Midnight Dan's PWM-from-raw-12 V drift. Do not take flats while the servo moves (firmware interlock), since the headroom can collapse during a stall-current step on an 11 V rail.

## 7a. Changes this would mean (not made)

- REQ-FP FP-08 and the Light Output description: replace the LM3409 1 A range with the linear sink, full scale about 100 mA, Vf 7.5–10.5 V, and a short/low-Vf cap.
- REQ-PB: add the sink's worst case (short at 16.5 V × I_max, about 1.6 W at 100 mA) to the box heat check.
- GLOSSARY "Light Output": drop "PWM for LED strips and EL inverters" if the PWM path goes, and state that smart commercial panels are powered from a Power Output.
- User docs: which panels fit pin 3, and how to gut a 5 V tracing pad.

## 8. Not verified

1. **No LED count, string layout or resistor value** was found for any commercial panel or tracing pad. The 3S + resistor model of the 12 V pads is inferred from the 7.8 V knee.
2. Lacerta FFB current and LED layout: not published. Measure one on the bench (V-I sweep 7–12 V like section 3.3).
3. WandererCover V5 0.8 A and 2280/18 cd/m²: from an Agena listing and manual (search excerpts; the pages are behind a Cloudflare check). The manufacturer page shows the specs only in images.
4. Artesky 250 mm 12 V 1 A: one retailer listing; dimming method unknown.
5. Pegasus FlatMaster's LED drive (PWM or CC, frequency): not stated. Banding at 1–2.5 s suggests low-frequency PWM [F].
6. Uniformity of a resistor-ballasted strip at 1–5 mA per segment on a current sink: not measured. Bench check with a flat at the lowest setpoint.
7. The A2 V-I numbers are read from a chart image, ±0.02 A.
8. Lumileds 2835R Vf table: two values without clear min/typ/max columns. The curve values were used.
9. The LED cold-temperature Vf coefficient (~2 mV/K per die) is a typical value, not from the datasheets read here.
10. Cloudy Nights and Stargazers Lounge pages were partly read via search excerpts (Stargazers Lounge returned 403). Threads 889445, 737595 and 612589 were read in full.
11. Deep Sky Dad FP2 manual PDF (> 10 MB) not opened. The product page specs were used.

## 9. Sources (read 2026-11-23)

Manufacturer:
- Pegasus Astro, FlatMaster 150L/250L Wi-Fi manual, 2-Oct-25: https://pegasusastro.com/wp-content/uploads/2025/10/FlatMaster150_250_WIFI_manual.pdf [P]
- WandererAstro, WandererCover V5 Basic page: https://www.wandererastro.com/en/h-col-226.html [P]
- Deep Sky Dad, flat panels shop page: https://shop.deepskydad.com/flat-panels/ [P]
- PrimaLuceLab, GIOTTO user manual v1.0 (2022-07-04): https://cdn.shopify.com/s/files/1/0071/4935/5059/files/GIOTTO-EN-user-manual.pdf [P]
- Lacerta, FFB25plus page: https://en.lacerta-optics.com/FFB25plus [P]
- Lumileds 2835R series spec sheet, version 20180730: https://cdn.shopify.com/s/files/1/0504/5334/8521/files/Lumileds_0.5W_2835_spec.sheetL128-XX80RA35000H1_2020.04_1.pdf [P]
- LEDYI, 2835SMD 60 LEDs strip specification: https://www.ledyilighting.com/wp-content/uploads/2021/10/2835smd-60leds-8mm-specification.pdf [P]
- rsteiling/FlatPanelDriver (README, firmware, datasheets TLC5917 and Bivar R20WHT-F-0160): https://github.com/rsteiling/FlatPanelDriver [P]
- Microchip, pic18f16q41-linear-led-current-regulator (repo description only): https://github.com/microchip-pic-avr-examples/pic18f16q41-linear-led-current-regulator [P]
- Gemini Motorized FlatPanel Plus: https://geminiastro.cc/products/flat-panel-plus/ [P]
- Gemini FlatPanel Standard: https://geminiastro.cc/products/flat-panel-standard/ and https://geminiastro.cc/downloads/ [P]
- Gemini manual flat panel board photo: https://www.cloudynights.com/forums/topic/988079-help-with-gemini-manual-flat-panel/ [F]
- Gemini SnapCap description: https://astrophotomag.blogspot.com/2019/11/gemini-telescope-design_30.html [P via blog]

Distributor / retailer:
- Agena Astro WandererCover V5 Basic and V4-EC listings (search excerpts): https://agenaastro.com/wandererastro-v5-basic-motorized-flat-panel-150mm-wcv5b-150.html, https://agenaastro.com/wandererastro-wanderer-cover-v4-ec-80mm.html [D]
- Cloudbreak Optics, Artesky flat box 250 mm: https://cloudbreakoptics.com/collections/manufacturer-by-artesky/products/flat-box-250mm [D]
- Cloudbreak Optics, Alnitak Flip-Flat: https://cloudbreakoptics.com/products/alnitak-flip-flat-electroluminescent-flat-fielding-device [D]
- Astroshop, Lacerta PWM dimmer: https://www.astroshop.eu/accessories/lacerta-pwm-dimmer-for-flat-field-mask-ffb/p,84691 [D]
- OPT, GIOTTO 430 listing: https://optcorp.com/products/primalucelab-giotto-430-smart-flat-field-generator [D]
- PB Tech Huion LB4: https://www.pbtech.com/product/KEYHUN4006/reg; vali.bg Huion LB4: https://vali.bg/en/product/25073/print [D]
- Amazon A4 pad listings (power 1.5–4.5 W, search excerpts), e.g. https://www.amazon.com/Tracing-Ultra-thin-Portable-Drawing-Lighted/dp/B071WRV452 [D]

Forum, blog and user measurements:
- Cloudy Nights 737595, "Inexpensive Large flat panel with ASCOM control" (Midnight Dan, V-I chart, 2020-11): https://www.cloudynights.com/forums/topic/737595-inexpensive-large-flat-panel-with-ascom-control/ [M]/[F]
- Cloudy Nights 889445, "Internal electronics of an LED artist's tracing pad?" (2023-08): https://www.cloudynights.com/forums/topic/889445-internal-electronics-of-an-led-artists-tracing-pad/ [F]
- Cloudy Nights 612589, "Any luck using a tracing board for flats?" (2018-03): https://www.cloudynights.com/forums/topic/612589-any-luck-using-a-tracing-board-for-flats/ [F]
- AstroWorld Creations, "Mastering Flat Frames (2/3): Flat Panels compared": https://astroworldcreations.squarespace.com/blog/understanding-flats-part-2-flat-panels-compared [F]
- Chris Woodhouse, Flat Maestro LED light panel readme V2 (2023): https://www.digitalastrophotography.co.uk/download/panel-readme.pdf [F]
- jlecomte/ascom-flat-panel: https://github.com/jlecomte/ascom-flat-panel [F]
- iFixit, Huion tracing light pad won't light up: https://www.ifixit.com/Answers/View/426222/Tracing+light+pad+won't+light+up,+any+advice+to+fix+it [F]
- EEVblog, LED tracing panel internals: https://eevblog.com/forum/reviews/whats-inside-this-lcd-panel-how-easy-to-modify [F]
- Stargazers Lounge threads 395266, 429011, 342719 (403 on fetch; search excerpts only) [F]
- AstroBin, Deep Sky Dad panel flickering on an EAGLE 5S (search excerpt): https://ssr.app.astrobin.com/forum/topic/166490/equipment/flat-panel-from-deepskydad-it-flickering-when-it-connected-to-the-eagle-5s [F]

Project inputs: [REQ-FP](../requirements/REQ-FP-flat-panel.md) (Light Output today, FP-08/FP-09), [REQ-PB](../requirements/REQ-PB-power-budget.md), `GLOSSARY.md` (Flat Panel Cover, Flat Panel Port, Light Output).

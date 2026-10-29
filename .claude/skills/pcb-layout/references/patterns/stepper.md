<!-- Split from the PCB placement and routing rules (MartinLaza, 2026-10-28), Section 5.5. Tags and tiers: ../../SKILL.md. -->

### 5.5 Stepper drivers (TMC2209 class) and BLDC/ESC-style half-bridge gate-driver stages

**Placement rules: TMC2209 / TMC2208 class**
- MOT-01 T0 [CITED] Exposed die pad to a GND plane with "as many vias as possible"; GND pins 3 and 18 to GND near the pin; pin 25 may be tied to GND. (TMC2209 datasheet rev 1.08/1.09)
- MOT-02 T0 [CITED] Sense resistors (RSA/RSB): low-inductance SMD (e.g. 1206 0.5 W; 0.5 W suffices up to ~1.2 A RMS), each near its BRA/BRB pin with its GND return at the pin; all filter caps as close as possible to their pins. (TMC2209 datasheet; elecfans mirror)
- MOT-03 T0 [CITED] Symmetrical layout, short straight traces of equal length for both sense resistors; no shared GND path between them; one solid common GND including sense returns. If using internal Rds(on) sensing, tie BRA/BRB to GND by the shortest path. (TMC2209 datasheet; elecfans mirror)
- MOT-04 T0 [CITED] VS: >= 100 uF low-ESR near the driver; 100 nF ceramic close to VS with shortest loop to the GND pad; supply slew < 1 V/us. (TMC2209 datasheet)
- MOT-05 T0 [CITED] Charge pump: CPI-CPO 22 nF, 50 V; VCP-VS 100 nF. 5VOUT: 2.2-4.7 uF low-ESR ceramic near the pin, shortest loop to the GND pad (5V-only mode: 10 uF + optional 10 ohm). VCC_IO 3.3-5 V with 100 nF. (TMC2209 datasheet)
- MOT-06 T2 [CITED] Optional output protection: 100 pF-1 nF (470 pF/100 V typical) at outputs; varistors between coil terminals for live-plug overvoltage. (TMC2209 datasheet)
- MOT-07 T2 [CITED] Thermal: 5x5 QFN is thermally critical at ~1.4 A RMS or more for extended periods; dissipation ~ I^2; Rds(on) 170 mOhm per switch at 25 C; ~100 C rise raises Rds(on) ~50%. (TMC2209 datasheet)
- MOT-08 T1 [INFERENCE] TMC2208 shares topology; verify pin names. A4988/DRV8825: same principles (bulk >= 47-100 uF near VMOT, 0.1 uF at each supply pin, sense ground to power ground at the chip); no datasheet fetched.
- MOT-09 T1 [INFERENCE] Do not split motor GND from logic GND under a TMC2209; keep VS-to-GND ceramic loop tight; logic signals exit on the side of the chip away from the motor outputs.
- MOT-10 T1 [INFERENCE] Land both sense-resistor GND pads on the plane with their own vias at the pad, not via a long shared trace.
- MOT-11 T2 [INFERENCE] Motor connector on the same edge as power-stage outputs with power input and bulk cap adjacent; logic header on the opposite edge; strain relief (mounting holes, cable-tie slot) for connectors.
- MOT-12 T1 [INFERENCE] Tie motor-current return and logic ground at one place: bulk-cap negative / driver GND pad; logic returns not through the motor return pour.
- MOT-13 T2 [INFERENCE] DIAG/step/dir/UART away from motor output copper and VS pours; series 100-470 ohm plus 100 pF-1 nF filter on endstop/DIAG lines from cables; separate corridors for motor and endstop cables; twist motor pairs. PDN_UART 1 kohm series next to the MCU (verify against datasheet).
- MOT-14 T1 [VERIFY] TMC2209 datasheet Sec. 21 body (layer count, copper area, via count, layout figure) was never retrieved. Read it before final layout. TMC2209 UART/step/dir/DIAG routing: no source.

**Placement rules: gate-driver half-bridge (BLDC/ESC)**
- BLDC-01 T1 [CITED] Gate driver as close as possible to the FETs; low-ESR/ESL caps close to the IC between GVDD-GND and BST-SH; confine gate charge/discharge currents to a small area; keep the bootstrap recharge loop (cap, diode, GVDD cap, low-side body diode) short and small. (TI LM2103)
- BLDC-02 T1 [CITED] Minimize inductance between high-side source and low-side drain (SH) to limit negative transients; electrolytic plus good ceramic from MOSFET drain to GND. (TI LM2103)
- BLDC-03 T1 [CITED] FETs on the same layer, close together; gate resistors near gates; VDRAIN bypass caps near high-side drains; VDRAIN-LSS caps near low-side sources; RC snubbers parallel and close to FETs; high-side gate and switch-node traces close together. (TI motor-driver layout docs)
- BLDC-04 T1 [CITED] Priority order of caps closest to the driver: charge pump (VCP-VM, CPH-CPL) and/or bootstrap first; then DVDD and GVDD; then VM/PVDD, VGLS, AVDD, VREF. (TI motor-driver layout best practices)
- BLDC-05 T1 [CITED] Bulk caps near the power entry, > 10 uF low-ESR, multiple vias to the power plane; bypass < 0.5 cm from the device; trace length-to-width <= 3:1; smaller value closest; current-sense amp decoupling ~1 nF. (TI motor-driver layout)
- BLDC-06 T1 [INFERENCE] Order: (1) ceramic bulk caps directly across each half-bridge HS drain / LS source pair; (2) FET pair with common pad edge; (3) gate driver adjacent with short gate resistors; (4) bootstrap cap at BST/SH pins; (5) route sense last.
- BLDC-07 T1 [CITED] Shunt in line with the power stage near the CSA; high-side at star point supply to HS sources; low-side between LS FET source and star ground; tightly coupled differential pair from shunt pads; net tie between device and shunt; filters at the amp (example 100 pF, 1 kohm). Example: 1 mOhm at 20 A = 400 mW, 20 mV. (TI motor-driver layout)
- BLDC-08 T1 [CITED] VDS-sense mode: route SHx and SNx with Kelvin connections across the drain and source of the low-side FETs. (DRV8353F datasheet)
- BLDC-09 T1 [CITED] DRV835x typical values: CPH-CPL 47 nF; VCP-VDRAIN 1 uF 16 V; VGLS 1 uF 16 V; DVDD 1 uF 6.3 V; VM 0.1 uF + >= 10 uF local; VREF 0.1 uF; AGND and GND to system ground. (DRV8353F datasheet)
- BLDC-10 T1 [CITED] Real example: OpenESC 4-in-1 (20x20 mounting, ~31.3x33.1 mm): 6 layers 1.69 mm, 24 DOY180N03T FETs, NSG2065Q driver per channel, 0.2 mOhm 2512 shunt in +BATT, INA186A3, two SMF24A TVS at input. Dense ESCs lean on many layers. (OpenESC DESIGN.md)
- BLDC-11 T1 [INFERENCE] TVS on motor supply right at the power input with a direct wide GND connection; ESC battery plug-in inrush: electrolytic bulk helps damp; avoid ceramic-only bulk on long leads (LC ring).
- BLDC-12 T1 [INFERENCE] Phase-node copper large enough for current/heat but no larger (capacitive coupling/EMI); away from sense lines.
- BLDC-13 T1 [INFERENCE] Ringing: reduce primarily by loop area, then gate resistor (slower dv/dt), then snubber.

**Orientation rules (motor/BLDC)**
- MOT-20 T1 [CITED] Same-side, symmetrical layout; do not stagger passives; no right-angle traces. (TI motor-driver layout)
- MOT-21 T1 [INFERENCE] 2-layer ESC: FETs and caps on top, power pours on both layers stitched; use 4-layer with L2 as solid adjacent GND return under the power loop when possible; 2 oz outer reduces I^2R and thermal R.

**Routing rules (motor/BLDC)**
- MOT-30 T1 [CITED] Gate-drive traces 15-20 mil min (20 mil for 1 oz), wider for more current; max 2 vias per gate path. (TI motor-driver layout)
- MOT-31 T1 [CITED] Polygon pours repeated on layers for high-current paths; stitch the phase node across layers; wide buck switch node. (TI motor-driver layout)
- MOT-32 T1 [CITED] Continuous ground plane on 4-layer or larger 2-layer boards; space vias so they do not perforate the plane; star ground for signals, single-point ground for power distribution. 2-layer without a plane: ground gridding; isolate power FETs, bootstrap, charge pumps as noise sources. (TI motor-driver layout)
- MOT-33 T1 [CITED] If ground is split, join by low-impedance link (0 ohm/net tie) near the driver; traces/vias cutting through planes hurt heat dissipation. (TI motor-driver layout best practices)
- MOT-34 T1 [CITED] Do not run noise-sensitive traces parallel to switching signals.
- MOT-35 T1 [INFERENCE] Stepper 1-2 A RMS: traces >= 1 mm (40 mil) within the 3 A / 50 mil line at 1 oz; pours for GND/VM; >= 2 vias per transition.
- MOT-36 T1 [INFERENCE] FPV 10-40 A peaks: 10 A continuous 1 oz needs ~300 mil at 10 C rise per Section 3.5 (2 oz roughly half, unconfirmed); full-board pours on multiple layers stitched with many vias; size for RMS and check pulse heating separately; battery/solder pads >= 3 mm with pour into bulk cap and FET drain.
- MOT-37 T1 [CITED] Forum plan, not validated: 3 mm traces for 5 A / 24 V and 0.8 mm for 2 A / 3.3 V on 1 oz. (KiCad forum) Do not use as a rule.

**Via rules (motor)**
- MOT-40 T0 [CITED] Thermal vias under the pad: 20 mil pad / 8 mil hole; arrays; full connection (no thermal reliefs); no mask over them. Source also shows garbled "7.874 mil by 19.874 mil" size for wicking: do not rely on it. (TI motor-driver layout) JLC-compatible start: 0.3 mm / 0.6 mm, ~1.0 mm pitch [INFERENCE].
- MOT-41 T1 [CITED] No vias between a bypass cap and the active device or between cap pin and IC supply/ground pin. (TI motor-driver layout)
- MOT-42 T1 [CITED] Multiple vias at current entry/exit; see CUR-07 and CUR-08; about 1 A per via order-of-magnitude, ~10+ vias per 10 A [INFERENCE].

**Typical mistakes**
- Sense resistors with a shared or long return; asymmetrical routing.
- Thermal relief on the exposed pad; mask over thermal vias.
- VS bulk cap far from the driver; no 100 nF at VS.
- Charge pump caps placed after others.
- Motor connector far from the driver edge; weak strain relief.
- Gate drive loop crossing the power loop; vias in gate path > 2.
- Shunt sense routed as two unrelated traces.

**Review checklist**
- [ ] Exposed pad vias dense, unmasked, full connection.
- [ ] Sense resistors symmetrical, at pins, own GND vias.
- [ ] >= 100 uF + 100 nF at VS; 22 nF CPI-CPO; 100 nF VCP-VS; 2.2-4.7 uF 5VOUT near pin.
- [ ] Supply slew < 1 V/us; hot-plug/TVS considered.
- [ ] Bypass < 0.5 cm, no vias between cap and pin; smaller cap closest.
- [ ] Gate resistors at gates; driver adjacent; <= 2 vias per gate path.
- [ ] Bootstrap loop and switch node short/wide; snubbers adjacent to FETs.
- [ ] Shunt sense Kelvin pair with local filter.
- [ ] Current checked against Section 3.5; vias at transitions; 2 oz considered.
- [ ] Thermal check at >= 1.4 A RMS (TMC2209).

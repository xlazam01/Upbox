<!-- Split from the PCB placement and routing rules (MartinLaza, 2026-10-28), Section 5.3. Tags and tiers: ../../SKILL.md. -->

### 5.3 MCU decoupling, crystal, reset, debug (STM32, ESP32-class)

**Placement rules**
- MCU-01 T1 [CITED] STM32F4: one 100 nF ceramic per VDD pin plus a bulk >= 4.7 uF (typ. 10 uF) per supply set; "as close as possible", ST suggests the underside. (ST AN4488)
- MCU-02 T1 [CITED] STM32 VDDA: 100 nF + 1 uF; optional ferrite bead; VREF+ 100 nF + 1 uF; VSSA to the same ground as VSS. (ST AN4488)
- MCU-03 T1 [CITED] STM32F4 VCAP: 2 x 2.2 uF low-ESR (< 2 ohm) or 1 x 4.7 uF (< 1 ohm) for one VCAP pin. (ST AN4488). F0/G0 equivalents not retrieved [VERIFY].
- MCU-04 T1 [CITED] STM32 USB: VDDUSB 100 nF + 1 uF; OTG_HS_REXT 3 kohm +-1%; VBUS cap max 4.7 uF. (ST AN4879)
- MCU-05 T1 [CITED] ESP32-C3/S3: 10 uF before the power trace enters the chip; others close to pins with ground vias close to each cap's ground pad; RF supply pins 10 uF each (optionally + 0.1 or 1 uF). (Espressif)
- MCU-06 T1 [CITED] ESP32-C3 values: VDD3P3_CPU 0.1 uF; VDD_SPI 1 uF; VDD3P3_RTC 0.1 uF; VDD3P3 rail 10 uF + 0.1 uF with LC filter (inductor >= 500 mA); entrance >= 10 uF + ESD diode. (Espressif C3 schematic checklist)
- MCU-07 T1 [CONVENTION] 100 nF within ~2-3 mm of its pin; place the cap between the pin and any via or bulk cap so current flows through the small cap first; GND via beside the cap pad (< ~1 mm); GND via not shared between caps; 0402 or 0603.
- MCU-08 T1 [CONVENTION] On 2-layer with a ground pour on the back, prefer same-side caps instead of ST's underside tip.
- MCU-09 T1 [CITED] Crystal-to-clock-pin distance >= 2.0 mm (Espressif C3/S3). Another Espressif page (C6) is quoted as 2.4 mm. [VERIFY] Use the larger value when cheap.
- MCU-10 T1 [CITED] Crystal: no vias on clock in/out; ground copper and dense ground stitching around; vias of adjacent power traces kept away; complete GND beneath (L2 on 4-layer); no high-speed signals under the crystal; large inductors away; matching caps on both sides of the crystal at the trace end. (Espressif)
- MCU-11 T1 [CITED] Load capacitance: CL = CL1*CL2/(CL1+CL2) + Cs; example CL = 15 pF, Cs = 5 pF -> CL1 = CL2 = 20 pF (CL1 = 2*(CL - Cs)). (ST AN2867) Default Cs 3-5 pF [INFERENCE]; tune empirically (Espressif TX tone test, positive offset -> increase C).
- MCU-12 T1 [CITED] STM32 LSE: CL1/CL2 <= 15 pF; crystal CL <= 7 pF, never 12.5 pF; 32.768 kHz feedback 10-25 Mohm; probing disturbs the oscillator (~0.1 pF probe). (ST AN4488, AN2867)
- MCU-13 T1 [CITED] ESP32-C3 crystal: 40 MHz only, +-10 ppm, amplitude > 500 mV; optional series 24 nH on XTAL_P. (Espressif)
- MCU-14 T1 [CITED] TI: keep USB traces away from crystals, oscillators, clock generators, switching regulators, mounting holes, magnetics (no distance). (TI SPRACK9)
- MCU-15 T1 [CITED] ESP32-C3 CHIP_EN: R = 10 kohm, C = 1 uF; trace as short as possible; never floating; supervisor (~3.0 V) with slow/unstable supplies. (Espressif)
- MCU-16 T1 [CITED] ESP32-C3 straps: GPIO2, GPIO8, GPIO9; download boot GPIO2=1, GPIO8=1, GPIO9=0; GPIO9 pull-up; no large cap on GPIO9; pull GPIO2 up; hold time >= 3 ms after EN high. UART0 TX 499 ohm series; USB D-/D+ = GPIO18/GPIO19 with 22/33 ohm near chip. (Espressif)
- MCU-17 T1 [CITED] STM32: BOOT0/BOOT1 never floating; NRST 100 nF (or 10 nF); no external reset needed. SWDIO = PA13, SWCLK = PA14, SWO = PB3; internal pulls exist. (ST AN4488)
- MCU-18 T1 [CONVENTION] SWD header: VTref, SWDIO, SWCLK, GND (adjacent to SWDIO/SWCLK), NRST (+SWO). Cortex 10-pin 1.27 mm pinout: 1 VTref, 2 SWDIO, 3 GND, 4 SWCLK, 5 GND, 6 SWO, 7 KEY, 8 NC/TDI, 9 GNDDetect, 10 nRESET. [VERIFY] against Arm doc 101453. SWD traces < ~50 mm, away from crystal.
- MCU-19 T2 [CONVENTION] Each strap/boot net gets a labeled test pad or jumper; test points for 3V3, GND, UART TX/RX, NRST, BOOT; GND test point near signal TPs.
- MCU-20 T2 [CITED] Series resistors on flash/crystal/SDIO lines near the chip; UART TX series R near chip but away from the crystal. (Espressif)

**Orientation rules**
- MCU-30 T1 [CONVENTION] Orient decoupling caps with the power pad toward the pin and the ground pad toward the nearest ground via; crystal and load caps in a tight cluster, same layer as the MCU.
- MCU-31 T2 [CONVENTION] IC pin-1s in one or two directions.

**Routing rules**
- MCU-40 T1 [CITED] Espressif power: main 3.3 V >= 25 mil; VDD3P3 >= 20 mil; other 10 mil (C3) or 12-15 mil (ESP32); via drill on power traces no smaller than the trace width; >= 2 vias on power layer change; 2-layer: power on top, bottom vias only when necessary.
- MCU-41 T1 [CITED] Chip and nearby component ground pads contact the pour directly, not through traces. (Espressif)
- MCU-42 T1 [CITED] ESP32 QFN EPAD: >= 9 ground vias to the plane; EPAD paste in a square grid with vias in the gaps. (Espressif) Scale for other QFNs by pad size as a starting point [INFERENCE].
- MCU-43 T1 [CITED] ST: reference high-speed traces to GND (or PWR with 10 nF PWR-GND stitching cap).
- MCU-44 T1 [CONVENTION] Crystal traces < ~10 mm; 32 kHz as short as possible (< ~5-8 mm); load-cap grounds in a small local GND island joined to the plane at one point; no other nets under or between crystal pads on any layer on 2-layer boards; guard ring for 32 kHz; no switching noise nearby.
- MCU-45 T1 [CITED] ST memory interfaces: 50 ohm +-10% for SDMMC/FMC/QuadSPI; SDMMC and QuadSPI < 120 mm; SDMMC skew < 250 ps per 10 mm; FMC data group +-10 mm; clock >= 3x spacing from other signals; QuadSPI minimize layer changes and vias on clock. (ST AN4488)
- MCU-46 T1 [CITED] Espressif SDIO: 50 ohm +-10%, CMD/DATA within +-50 mil of CLK, total <= 2000 mil; S3 octal flash/PSRAM on inner layer where possible, 0 ohm series near chip, match lengths (no tolerance given). C3 SPI: 0 ohm series near chip; decoupling at VDD_SPI.
- MCU-47 T1 [CONVENTION] SPI/I2C/UART (hobby): 22-33 ohm series at the driver for fast edges and lines > ~50-100 mm; I2C pull-ups 2.2-4.7 kohm at 3.3 V for 100-400 kHz, one set per bus, bus capacitance < 400 pF; daisy-chain not stub; SPI up to 20-40 MHz on < 100 mm traces needs no matching; keep UART/GPIO away from the crystal and USB pair.
- MCU-48 T1 [CITED] Sensirion STC guide: I2C pull-ups proposed 10 kohm each. (Sensirion) Conflicts with 2.2-4.7 kohm convention; value depends on bus speed/capacitance [VERIFY per sensor datasheet].
- MCU-49 T3 [CONVENTION] 3W rule (center-to-center >= 3x width) ~70% crosstalk cut; 10W ~98%. Spacing scales with height above the plane instead: RT-30, RT-31 (`routing.md`).

**Via rules**
- MCU-50 T1 [CITED] No vias on crystal/clock traces (Espressif); minimal vias on QuadSPI clock; at least 2 vias on power layer changes.
- MCU-51 T2 [CONVENTION] Via beside the pad, not in the pad (wicking) unless filled/capped. QFP/QFN fan-out: dogbone 0.5-1 mm; stagger vias on 0.4-0.5 mm pitch; 0.5 mm pitch with 0.2 mm pads fits 0.2/0.4 mm vias at 0.1 mm clearance.
- MCU-52 T1 [CONVENTION] 4-layer SIG/GND boards: ~1-3 GND vias per signal via cluster.

**Typical mistakes**
- Decoupling cap placed next to the cap's own via, far from the pin.
- Cap sharing one GND via with another cap.
- Vias on crystal nets; signals under the crystal.
- Floating BOOT/EN; large cap on GPIO9 (download mode).
- Cut-out EPAD ground; thermal pad connected through thin traces.
- SWD header without adjacent GND.

**Review checklist**
- [ ] One 100 nF per supply pin at <= 3 mm (target <= 1-2 mm), GND via adjacent.
- [ ] Bulk per rail, VDDA/VCAP/VDD_SPI/RTC parts per datasheet.
- [ ] Crystal >= 2.0-2.4 mm from the pin; no vias; GND ring; nothing beneath.
- [ ] Load caps from CL formula, not copied.
- [ ] EN/NRST/BOOT/strap states defined; RC values per datasheet.
- [ ] SWD/UART/BOOT test access.
- [ ] EPAD vias >= 9 (ESP32 QFN) or per datasheet.

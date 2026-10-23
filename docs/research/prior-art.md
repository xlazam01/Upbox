# Prior art: commercial and open-source rig power/control boxes

Research for issue #3 (wayfinder map #1). Gathered 2026-10-23 from manufacturer pages and project repos. Source tiers: **[P]** primary (manufacturer page, project repo), **[S]** secondary (forum posts, retailer pages). Vendor pages are sometimes internally inconsistent; inconsistencies are noted rather than resolved.

## Comparison table

| Product | Power ports / ratings | Dew control | Focuser / rotator | Flat panel / cover | Host software | Price |
|---|---|---|---|---|---|---|
| Pegasus Ultimate Powerbox v3 [P1] | 20 A (240 W) in via XT60; 6 switchable 12 V up to 6 A each (per-port metering, constant or PWM); 2 always-on 12 V up to 8 A; 1 adjustable 3-12 V 3 A; 1 step-up 12-24 V 4 A; 1 relay 250 V/10 A; 8-port USB hub, each port software switchable | 3 PWM RCA outputs, 3 A each, 3 kHz; manual duty % or AutoDew from onboard temp/humidity (dew point); external sensor preferred when present | Built-in stepper driver (RJ45), unipolar/bipolar up to 2 A/phase; many third-party motor cables listed (Moonlite, Robofocus, Lakeside, ...); no rotator mentioned | None | ASCOM 6 (Unity server; focuser, ObservingConditions, Switch), native Alpaca, INDI/INDIGO, NINA, USB or Wi-Fi, web UI, USB or Wi-Fi firmware update | Not on vendor page; retailers about GBP 540 / CHF 559 / EUR 672 / USD 717-750 [S1] |
| Pegasus Pocket Powerbox Advance Gen2 [P2] | 4 x 12 V sharing 10 A (page also says 12 A total); 1 adjustable 3-12 V 3 A; 1 USB power 5 V 3 A; 4-port USB hub | 2 PWM RCA channels, 5 A each; Auto via dew point | None built in | None | ASCOM 6.5, INDI, Unity (REST JSON API), TheSkyX plugin | Not on vendor page |
| Pegasus PPB Advance Gen3 [P3] | 14 A (168 W) in; 4 switchable 12 V up to 6 A each + 1 always-on; adjustable 3-19 V 3 A; USB hub 4xUSB3 + 2xUSB2; USB-C PD | 2 PWM RCA, 5 A each; AutoDew | Stepper driver 1.5 A/coil | None | ASCOM 7 + native Alpaca, INDI, web dashboard | Not listed; "expected late October 2026" |
| PrimaLuce EAGLE6 (current line) [P4] | It is a Windows 11 computer with power: 4 x 12 V remote on/off (limit adjustable about +/-1 A, per-port rating not stated), 3 x variable 0-12 V ports for dew heaters (3-12 V in EAGLE Manager X); input up to 16 A; 10 USB (6 x USB 2.0, 4 switchable) | Variable ports; automatic dew point control needs the separate ECCO2 add-on [P5] | No direct motor driver; GHOST mode bridges PLL devices (SESTO SENSO 2, ESATTO, ARCO, ...) over WiFi as a COM device | None | EAGLE Manager X; any Windows software on the onboard PC; ECCO2 ASCOM driver is monitor-only | EUR 1,143 (EAGLE6) to EUR 3,270 (XTM) [P4]; ECCO2 EUR 160 [P5] |
| Deep Sky Dad AF3 focuser [P6] | n/a, 12-14 V, >= 1 A supply | n/a | Direct-drive stepper, no gearbox, 1/256 microstepping; variants 14 / 24 / 70 N·cm; optional temp sensor and hand controller | n/a | ASCOM, INDI | EUR 145 (+EUR 20 temp sensor) |
| Deep Sky Dad Field Rotator FR1 [P7] | External supply | n/a | Rotator, 17.5 mm thick, 750 g, 8 kg payload, M48; motor not stated | n/a | ASCOM, INDI, ASIAIR; .NET 5 control panel | from EUR 350 |
| Deep Sky Dad Flap panel FP2 PRO / Observatory OFP2 [P8] | USB-C data, separate 12 V supply (retailer: 12 V 3 A [S2]) | Built-in LED heater on flap | n/a | Motorized flap, 270 degree range, obstacle detection, LED panel; closed flap acts as dust cover | ASCOM, INDI, ASIAIR | Not on vendor page |
| Deep Sky Dad DC HUB 2 [P9] | 12 V 8 A in; 5 x 12 V barrel outputs; 2 x USB 5 V 3 A; self-resetting fuse (4 A hold / 8 A trip) | None (outputs can power dew straps) | n/a | n/a | None (passive) | from EUR 50 |
| myFocuserPro2 (open) [P10] | n/a | n/a | Arduino Nano/ESP32 + DRV8825, L298N, L293D, ULN2003, TMC2225/2209 stepper drivers; temperature compensation | n/a | ASCOM, INDI, Linux and Windows apps, Android Bluetooth app | DIY. License unclear: page names none and says code may not be reused without author's permission |
| mlemczyk/Telescope-Powerbox [P11] | 2 dew outputs + 1 fan, MOSFET switched; ACS712 current sensing; ratings not given | Per-heater duty linear between dew point and ambient using DS18B20 probe; offset adjustable | none | none | Arduino UNO R4 WiFi web page; Windows ASCOM Switch driver with hard-coded IP | Unlicense; 2 commits, untested in the field |
| zUrp-Astronomics/Kraken [P12] | 12 V 20 A XT60 in (250 W); 2 fixed 12 V 3 A; 2 controllable (12 V 3 A or 3-10 V 4 A); 2 USB power 1-5 V 2 A; 6-port USB; ESP32 | not mentioned | none | none | not described | HW: Open Community License 1.1; FW: GPL-3.0; WIP, "nothing validated on real hardware" |
| jlecomte/ascom-flat-panel [P13] | n/a | n/a | n/a | No moving parts: LED strip edge-lighting a light-guide plate + acrylic diffuser; Seeeduino XIAO SAMD21, MOSFET, buck converter; 20 kHz PWM | Windows ASCOM driver DLL | MIT; archived, successor wireless variant exists |
| 10thTeeAstronomy/DarkLight_CoverCalibrator [P14] | n/a | n/a | n/a | Servo(s) flip cover up to 270 degrees, wall-mounted light panel, smooth (non-PWM) brightness circuit; combined flip-flat possible | ASCOM ICoverCalibrator, Alpaca (implied), INDI, Windows app | CC BY-NC 4.0 (non-commercial) |

Other open flat-panel/cover repos found, not examined in depth (GitHub search 2026-10-23): florindumitrescu94/PopUp_AFP (Arduino Nano), Crowdedlight/EspFlatPanel (ESP32 wireless), letelescope/ascom-flat-panel (ASCOM + INDI), lindekai/FlipFlatPanel, byHrast/byHrast_FlatPanel_DustCover. The Q-Astro Dew Monitor (QuidneIT) is a C# app plus Arduino firmware for two dew heaters.

**Not verified:** PrimaLuce EAGLE Core and EAGLE 5 pages returned 404 / are no longer listed, so EAGLE Core specs are not captured. Pegasus Pocket Powerbox pages disagree on totals (10 vs 12 A) and ASCOM version. DSD motor driver ICs and currents are not published on product pages.

## Observed patterns

- **Power architecture.** Commercial boxes converge on a 12 V input of 14-20 A with a mix of fixed, individually metered/switchable ports at 3-8 A, plus 1-2 adjustable-voltage ports (3-12 V for cameras, up to 24 V on UPBv3 and 19 V on PPBA Gen3). Pegasus meters current per port and cuts off above 14.5 V input [P1][P2].
- **Dew control.** Pegasus: PWM on RCA connectors, 2-3 channels at 3-5 A, with an "auto" mode keyed to dew point from an onboard temp/humidity sensor [P1][P2][P3]. PrimaLuce: variable-voltage ports, with automatic dew point control sold as a separate module (ECCO2, 3 probes, 3 heater ports on the Eagle) [P4][P5]. The open Telescope-Powerbox shows a simple dew-point-to-ambient linear mapping per probe [P11].
- **Focuser/rotator.** Pegasus integrates a stepper driver in the power box (RJ45, up to 2 A/phase, broad motor-cable compatibility) [P1]. Deep Sky Dad ships focuser, rotator and flap panel as separate USB devices, each with its own cable and supply, with ASCOM and INDI drivers [P6][P7][P8]. myFocuserPro2 uses cheap off-the-shelf stepper driver modules, including TMC2209 [P10]. No source reviewed integrates focuser, rotator, flat panel and power in one box.
- **Flat panel and cover.** Commercial: motorized flap carrying the LED panel (DSD), doubling as dust cover when closed, 270 degree travel, obstacle detection [P8]. Open source: no-moving-part LED + light-guide panel [P13] or servo flip cover + panel [P14]. Both map to the ASCOM CoverCalibrator concept. Low-frequency PWM dimming causes banding in short exposures; 20 kHz fixed it for one project [P13].
- **Host stack.** Pegasus: serial-over-USB (VID 303a / PID 9005, 115200 8N1 [S3]), vendor Unity app mediating ASCOM, plus native Alpaca on newer models and INDI drivers. PrimaLuce is Windows-centric. Open-source projects are mostly Windows ASCOM only; INDI support is the exception.
- **Price.** Full-featured power+hub boxes cost about 500-750 USD/EUR; single-function DSD parts cost EUR 50-350; an Eagle computer costs EUR 1,100+.

## Recurring user pain points (secondary sources: Cloudy Nights; anecdotal, mixed models)

- USB dropouts and random hub-port shut-offs after vendor app (Unity) updates [S4]; "disconnection woes" threads across Pegasus models [S5].
- Dependence on connection order between vendor app and imaging software [S6].
- Voltage drop or power-box load causing a downstream powered hub to disconnect [S6].
- Unstable port naming on Linux/INDI with several serial devices (reported for v2) [S7]; a v3 owner reports the box does not assign stable unique ports to its USB outputs [S8].
- A v3 board reportedly burned out by a short on a dew heater port (single report, vendor attribution) [S8].
- Vendor ecosystem friction: older drivers marked obsolete as hardware generations change [P2]; open projects with a hard-coded IP or an unclear license [P10][P11].

Note: [S4]-[S8] come from search-result summaries; Cloudy Nights pages themselves were not opened (one returned 403).

## Implications for UpBox v1

1. **Port budget is in a well-understood range.** A realistic v1: about 12 V / 15-20 A input; 4-6 switched 12 V ports at 5-6 A with per-port current sensing; 2-3 PWM dew channels at 3-5 A; 1-2 adjustable-voltage Camera Power Ports (3-12 V). Per-port metering and an input over-voltage cutoff (14.5 V on Pegasus) are the commercial norm.
2. **Dew control should be a firmware feature, not a separate module.** Auto dew from the onboard ambient sensor, with optional probes, matches Pegasus and beats PrimaLuce's paid add-on. Needs temp/humidity plus dew point on the box.
3. **Integrating focuser, rotator and flat/cover is the differentiator.** No reviewed product bundles all of them; DSD needs separate boxes, cables and drivers. This supports one box and one USB link, at the cost of MCU pin and driver budget. TMC2209-class drivers are a proven low-cost option [P10]; two stepper drivers would cover focuser plus rotator.
4. **Flat panel and cover stay a separate unit at the scope front**, with the box supplying power and signal. Model both on the ASCOM CoverCalibrator / INDI dust-cap + light-box interfaces; use high-frequency (about 20 kHz or better) or analog dimming to avoid short-exposure banding [P13]. Servo vs stepper for the cover remains open for the prototype; both appear in the wild [P8][P14].
5. **Host protocol matters more than hardware.** Most pain points are USB stability, vendor-app layering on Windows, and port identity on Linux. v1 should present a stable device identity (serial number in USB descriptors), avoid depending on a vendor mediator app for basic ASCOM/INDI operation, and have a clear reconnect/recovery path. Native Alpaca (as Pegasus now ships) is worth weighing for the driver architecture ticket.
6. **No USB hub** (already out of scope): the hub is the most complained-about subsystem in the references, and per-port USB switching is largely a workaround for it.
7. **Licensing.** Reuse of open projects is limited by their licenses (CC BY-NC, unclear myFocuserPro2 terms). Treat them as design references, not code sources, and pick explicit licenses for hardware and firmware from the start.

## Sources

Primary
- [P1] Pegasus Astro Ultimate Powerbox v3: https://pegasusastro.com/products/ultimate-powerbox-v3/
- [P2] Pegasus Astro Pocket Powerbox Advance Gen2: https://pegasusastro.com/products/pocket-powerbox-advance-gen2/
- [P3] Pegasus Astro Pocket Powerbox Advance Gen3: https://pegasusastro.com/products/pocket-powerbox-advance-gen3/
- [P4] PrimaLuce Lab EAGLE6: https://www.primalucelab.com/eagle/eagle6-computer-for-telescopes-and-astrophotography.html and category https://www.primalucelab.com/computer-and-software/eagle/
- [P5] PrimaLuce Lab ECCO2: https://www.primalucelab.com/ecco/ecco2-environmental-computerized-controller-for-eagle.html
- [P6] Deep Sky Dad AF3: https://shop.deepskydad.com/product/af3/
- [P7] Deep Sky Dad Field Rotator: https://shop.deepskydad.com/product/field-rotator-1/
- [P8] Deep Sky Dad flat panels: https://shop.deepskydad.com/flat-panels/ and https://shop.deepskydad.com/product-category/flat-panels/motorized-flap-panel/
- [P9] Deep Sky Dad DC HUB 2: https://shop.deepskydad.com/product/dc-hub-2/
- [P10] myFocuserPro2: https://sourceforge.net/projects/arduinoascomfocuserpro2diy/
- [P11] https://github.com/mlemczyk/Telescope-Powerbox
- [P12] https://github.com/zUrp-Astronomics/Kraken
- [P13] https://github.com/jlecomte/ascom-flat-panel
- [P14] https://github.com/10thTeeAstronomy/DarkLight_CoverCalibrator

Secondary
- [S1] Retailer prices: https://www.rothervalleyoptics.co.uk/pegasus-ultimate-powerbox-v3.html, https://deep-space-astronomy.ch/en/product/ultimate-powerbox-v3/, https://www.astronome.fr/accessoires/3251-ultimate-powerbox-v3-pegasus-astro.html, https://cloudbreakoptics.com/collections/new-hot-and-awesome-by-pegasus-astro/products/ultimate-power-box-v3
- [S2] Retailer FP2 PRO XL listing (12 V 3 A): https://milehighastro.com/products/used-deep-sky-dad-flap-panel-fp2-pro-xl-for-8-inch-telescopes
- [S3] Pegasus UPBv3 command list (VID/PID, baud): https://pegasusastro.com/?p=6301
- [S4] Cloudy Nights, Powerbox Advance USB 2.0 port issue with Unity: https://www.cloudynights.com/forums/topic/963824-pegasus-powerbox-advance-usb-20-port-issue-with-unity-version-284693435/
- [S5] Cloudy Nights, Pegasus astro (dis)connection woes: https://www.cloudynights.com/forums/topic/977582-pegasus-astro-disconnection-woes/
- [S6] Cloudy Nights, Issues with Pegasus Saddle PowerBox: https://www.cloudynights.com/forums/topic/966587-issues-with-pegasus-saddle-powerbox/ and Pocket Powerbox disconnecting: https://www.cloudynights.com/forums/topic/733895-pegasus-pocket-powerbox-disconnecting-from-computer/
- [S7] INDI forum, Ultimate Powerbox v2 connectivity issues: https://casite-460905.cloudaccess.net/forum/general/5614-ultimate-powerbox-v2-connectivity-issues.html?start=24
- [S8] Cloudy Nights, Warning about the Ultimate PowerBox V3: https://www.cloudynights.com/forums/topic/964888-warning-about-the-ultimate-powerbox-v3-pegasus/

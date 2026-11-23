# UpBox 3D models

3D models for the Base Unit footprints that KiCad's 3D library has no model for, so the 3D view, `pcbgen --render` and the STEP export show the real connectors and the front panel fit can be checked.

**The STEP files are not in git.** None of the sources grants redistribution: Same Sky's [CAD Model Terms](https://www.sameskydevices.com/cad-model-terms) keep the models Same Sky's property, and LCSC/EasyEDA models state no licence. [`models.toml`](models.toml) records where each file comes from, and its hash.

## Fetch

```
python hw/lib/UpBox.3dshapes/fetch.py
```

The script downloads every model with a `url` and checks its SHA-256. The three Same Sky models sit behind a terms checkbox, so they are a manual step. For each one, the script prints the page and what to do:

1. Open the page, for example <https://www.sameskydevices.com/product/resource/3dmodel/rcj-041>.
2. Pick **STEP AP214**, tick *I agree to Same Sky's CAD Model Terms*, and click **Download**.
3. Save the `.step` file from the zip into this folder under the name `models.toml` gives (`SameSky_RCJ-041.step`, `SameSky_MJ1-3510-SMT-TR.step`).

The `_black` J3 model is made from the downloaded one with `python recolor.py SameSky_SJ1-42534-SMT-TR.step SameSky_SJ1-42534-SMT-TR_black.step` (needs `python -m pip install cadquery-ocp`).

Run `fetch.py --check` to list what is missing without downloading anything. If a source starts serving a different file, the script reports `CHANGED` and keeps the old one: check the new file's alignment, then update the hash.

## How the footprints use them

- **UpBox.pretty footprints** carry their own `(model "${KIPRJMOD}/../lib/UpBox.3dshapes/<file>" ...)`. That path is right for a project one level under `hw/` (the Base Unit, and the footprint editor opened from it).
- **Stock KiCad footprints** that name a model KiCad 10 doesn't ship get one from `[footprints]` in `models.toml`. Some point to a file here. Others point to a stock model of the same package under another name (`${KICAD10_3DMODEL_DIR}`, nothing to fetch).
- **pcbgen** (`--place`) gives every placed footprint its library's models and rewrites the project path for the board's depth. The block-test boards under `hw/blocktest/<block>/` get `${KIPRJMOD}/../../lib/...`.

Mounting holes and test points have no model on purpose.

## Models

| File | Footprint | Source | Placement notes |
|---|---|---|---|
| `SameSky_RCJ-041.step` | `UpBox:RCA_SameSky_RCJ-04_Horizontal` (J9, J10) | Same Sky CAD library (manual) | Front studs in the slots, floor on the board, axis 6.5 mm, body face at y −8.5. Terminal 2's hook crosses its slot diagonally |
| `SameSky_MJ1-3510-SMT-TR.step` | `UpBox:Jack_3.5mm_SameSky_SJ1-351x_Horizontal` (J4, J5) | Same Sky CAD library (manual) | The mono part that is fitted. Its tabs land on the sleeve, tip-switch and tip pads; the two ring pads stay empty |
| `SameSky_SJ1-42534-SMT-TR.step` | source of the `_black` file below | Same Sky CAD library (manual) | Offset (0, 2.5, 2.5), rotate (-90, 0, 180), the same frame as the MJ1-3510: pegs at model z -4.5/-9.0 on the holes at y 2.0/6.5 |
| `SameSky_SJ1-42534-SMT-TR_black.step` | `UpBox:Jack_2.5mm_SameSky_SJ1-4253x_Horizontal` (J3) | `recolor.py` on the file above | Same Sky ships it as one solid in one colour; `recolor.py` colours the thin sheet-metal faces silver and the rest black, like the product photo |
| `XUNPU_PJ-242.step` | `UpBox:Jack_2.5mm_XUNPU_PJ-242_Horizontal` (J3's earlier option, not on a board) | LCSC C49284719 | |
| `BOOMELE_AV-5.step` | `UpBox:RCA_BOOMELE_AV-5_Horizontal` (not on a board) | LCSC C18080 | Best fit only: the model's terminals are 4.7 mm apart, against 3.9 mm in the footprint (from the datasheet) |
| `TI_LM74800QDRRRQ1.step` | `UpBox:Texas_DRR0012E_WSON-12-1EP_3x3mm_P0.5mm_EP1.3x2.5mm` (U201) | LCSC C3215600 | |
| `TI_TPS259470LRPWR.step` | `UpBox:Texas_RPW0010A_VQFN-HR-10_2x2mm_P0.5mm` (U701, U902, U1001, U1801) | LCSC C3662793 | |
| `AMASS_XT60PW-M.step` | `Connector_AMASS:AMASS_XT60PW-M_1x02_P7.20mm_Horizontal` (J1) | LCSC C98732 | |
| `Molex_43045-0200.step` | `Connector_Molex:Molex_Micro-Fit_3.0_43045-0200_2x01_P3.00mm_Horizontal` (J6–J8, J17, J18) | LCSC C122431 | |
| `Molex_43045-0400.step` | `…43045-0400_2x02…` (J13) | LCSC C122413 | |
| `Molex_43045-0600.step` | `…43045-0600_2x03…` (J11, J12) | LCSC C127367 | |
| `HRO_TYPE-C-31-M-12.step` | `Connector_USB:USB_C_Receptacle_HRO_TYPE-C-31-M-12` (J2) | LCSC C165948 | |
| `Sensirion_SHT40-AD1F-R2.step` | `Sensor_Humidity:Sensirion_DFN-4_1.5x1.5mm_P0.8mm_SHT4x_NoCentralPad` (U2101) | LCSC C7461846 | |

Stock models used for another footprint of the same package (KiCad library licence, CC-BY-SA 4.0 with the design exception; resolved from the KiCad install, not copied):

| Footprint | Model | Difference |
|---|---|---|
| `Package_SO:TI_SO-PowerPAD-8_ThermalVias` (U901) | `HTSOP-8-1EP_3.9x4.9mm_P1.27mm` | none: the library names a file that doesn't exist |
| `Package_DFN_QFN:WQFN-24-1EP_4x4mm_P0.5mm_EP2.45x2.45mm` (U1901) | `Texas_RTW_WQFN-24-1EP_4x4mm_P0.5mm_EP2.7x2.7mm` | none: TCA6416A's package is RTW |
| `Package_DFN_QFN:VQFN-28-1EP_5x5mm_P0.5mm_EP3.7x3.7mm_ThermalVias` (U1601, U1701) | `QFN-28-1EP_5x5mm_P0.5mm_EP3.35x3.35mm` | exposed pad 3.35 against 3.7 |
| `Package_SO:HVSSOP-10-1EP_3x3mm_P0.5mm_EP1.83x1.89mm` (U1002) | `MSOP-10_3x3mm_P0.5mm` | no exposed pad drawn |
| `Package_SO:Infineon_PG-TSDSO-14-22` (U1101, U1201, U1301, U1401, U1501) | `TSSOP-14_4.4x5mm_P0.65mm` | body 4.4 mm wide against 3.9 |

Offsets and rotations were set by rendering each footprint alone with the model (top, side and bottom views) and matching pins, pegs and studs to the pads and holes.

Front and back edges of the Base Unit, before (top half) and after (bottom half):

![Front edge](img/front_edge.jpg)
![Back edge](img/back_edge.jpg)

`kicad-cli pcb render` (and so `pcbgen --render`) takes its model switches from your KiCad 3D viewer settings. If *Through-hole models* is off there, the connectors don't render; pcbgen's render turns it on in a temporary copy of the settings.

# Schematic readability and hierarchical design: research

Input for a schematic requirements spec that an AI agent follows when generating KiCad schematics from code (tool not yet chosen: atopile, SKiDL, circuit-synth or similar). Terms follow `GLOSSARY.md` (Power Output, Dew Channel, Stepper Channel, Flat Panel Port, Light Output, and so on).

Researched 2026-10-23. Source tags: **[P]** primary (standards body, KiCad, manufacturer), **[S]** secondary (vendor blog, forum). Every claim carries a URL. Section 8 lists what could not be verified.

## 0. Summary for the reviewer

1. KiCad's own documentation supports almost everything the owner asked for: sub-sheets, one sheet file instantiated many times, sheet pins matched to hierarchical labels, text boxes, and `${...}` variables. [P]
2. Gap: public primary sources on drawing style (flow direction, decoupling placement) are thin. IPC-2612, the one standard that covers this, is paywalled. Only its scope and table of contents are public; they show it covers bypass capacitors, junctions, power and ground, net naming and hierarchical descriptions. Style rules below therefore mix that TOC, manufacturer layout guidance, and convention. Convention is marked as such.
3. KiCad **power symbols are global**: two power symbols with the same value connect anywhere in the design. A per-instance rail (for example each Power Output's switched output) must never be a power symbol, or the channels short together. Use hierarchical pins.
4. A multi-instance sheet is one `.kicad_sch` file used by several sheet symbols, each with a unique sheet name. References differ per instance. Edits to the file apply to every instance. Per-instance data belongs in sheet fields on the parent's sheet symbol.
5. KiCad ERC already catches: pin/sheet-pin mismatch, unannotated or duplicate references, unresolved `${var}`, unconnected pins, off-grid pins, four-way junctions (severity Ignore by default, so CI must raise it).
6. The owner's expectations are all feasible. Decision needed: a sheet per channel versus per BTS7008 package (the -2EPA datasheet is a dual-channel device).

## 1. Readability rules

### 1.1 Layout

| Topic | What the sources say | Source |
|---|---|---|
| Flow direction | Signals left to right (inputs left, outputs right); voltage generally steps down left to right across a regulator; current top to bottom. Altium notes a boost converter as an exception. Convention, not a standard requirement. | [S] https://resources.altium.com/p/creating-elegant-and-readable-schematics |
| Standard coverage | IPC-2612 has "Signal Paths" (6.6), "Power and Ground" (6.5), "Legibility" (4.3), "Junctions" (6.2). Contents paywalled; only headings public. | [P] https://www.ipc.org/TOC/IPC-2612.pdf |
| Symbol pin layout | IPC-2612-1 has "Rules Pin Assignment", "Pin Grouping", "Grid Layout and Symbol Proportion Concepts"; it says symbol input, output, ground and voltage arrangement must fall on a Cartesian coordinate system. Specific rules paywalled. | [P] https://www.ipc.org/TOC/IPC-2612-1.pdf |
| Grid | KiCad default schematic grid is 50 mil (1.27 mm). Wires connect to wires or pins only if ends coincide exactly. ERC flags pins or wire ends off the connection grid (Warning). | [P] https://docs.kicad.org/9.0/en/eeschema/eeschema.html ("Grids and snapping", "List of ERC checks") |
| Symbol grid | IEEE 315-1975 symbols have connection points on a modular grid. Standard is Inactive-Reserved. | [P] https://standards.ieee.org/ieee/315/515 |
| Junctions | Crossing wires are not connected unless a junction dot is placed; KiCad auto-adds dots where a wire ends on a wire. ERC "Four connection points are joined together" exists (cross junctions "sometimes considered harmful"), default severity **Ignore**. | [P] KiCad manual, "Wire Junctions" and "List of ERC checks" |
| Wires through symbols | No source states a rule. KiCad ERC has "Wires not connected to anything" and "Label connects more than one wire". Treat as convention. | [P] KiCad manual, ERC list |

### 1.2 Power and ground

- KiCad power symbols are virtual and global: two power symbols with the same Value connect anywhere in the schematic. Net-name priority, highest first: global labels, power symbols, local labels, hierarchical labels, sheet pins. A net takes its name from the highest hierarchy level where it has a label. [P] KiCad manual, "Power Symbols" and "Net name assignment rules".
- `PWR_FLAG` (or any power-output pin) satisfies ERC "Input Power pin not driven by any Output Power pins" on rails fed from a connector. [P] KiCad manual, "PWR_FLAG".
- IPC-2612 includes "Ground and Power Table" (8.3) and "Common Voltage" (5.1). Content paywalled. [P] https://www.ipc.org/TOC/IPC-2612.pdf
- Convention (proposal, not source-backed): higher voltage above, ground below; ground as a power symbol everywhere; positive rails as power symbols only when system-wide (for example `+3V3`), otherwise hierarchical pins.

### 1.3 Decoupling

- TI TPS25925 datasheet layout section: place the ceramic capacitor closest to the IN and GND terminals and minimise the loop formed by capacitor, IN and GND. [P] https://www.ti.com/document-viewer/TPS25925/datasheet/layout (paraphrased)
- ADI MT-101 "Decoupling Techniques" covers decoupling, capacitor parasitics and placement. I could not retrieve the primary PDF (timeouts); only third-party mirrors appeared in search. [P, not read] https://www.analog.com/media/en/training-seminars/tutorials/MT-101.pdf
- IPC-2612 has "Bypass Capacitors" (4.6), so the standard addresses how they are drawn. Content paywalled.
- Consequence for schematics: the capacitor is drawn on the same sheet as its IC, joined to that pin's net by a short direct wire, so a reader and the layout step see the pairing. This is derived from PCB layout guidance; the datasheets speak only about placement on the board.

### 1.4 Wires versus net labels (convention, no primary source found)

- Wire: connections inside a functional group (IC to its own passives).
- Local label: a net that leaves the group but stays on the sheet, or a long run.
- Hierarchical label: sheet interface only.
- Global label / power symbol: only system-wide nets (GND, `+3V3`, `+5V`). KiCad ERC warns when a global label appears only once or when a local and a global label share a name. [P] KiCad manual ERC list.
- Altium advises power ports over long power wires. [S] https://resources.altium.com/p/creating-elegant-and-readable-schematics (only the first part of the page was read).

### 1.5 Text, annotation, naming

- Reference designators: class letter plus number, unique, `?` when unannotated; KiCad can number from sheet number times 100 or 1000 so references match pages. [P] KiCad manual, "Reference Designators and Symbol Annotation", "Annotation tool".
- Class letters: IEEE 315 "Class Designation Letter" and IEEE 200 / ASME Y14.44 (section 3). Letter tables are paywalled and not reproduced.
- IPC-2612 headings relevant to naming: "Net Naming Conventions" (7.1 Name Assignment, 7.2 Signal Descriptors incl. Low Level Signals and Signal Pairs, 7.3 Reserved Characters), "Component Pin Number Visibility" (6.3), "Unused Pins" (8.1.1), "Spares" (8.2). Content paywalled.
- KiCad label text supports overbar `~{NAME}`, sub/superscripts and variables. ERC warns on labels differing only in case. [P] KiCad manual, "Text markup", ERC list.
- Cadence advises descriptive net names over auto names like `Net00045` and a written naming convention. [S] https://resources.pcb.cadence.com/i/1541046/10
- Proposal: suffix `_N` for active-low (safe in netlists and generators; whether `~{}` markup survives into the net name was not verified); rails `+12V_IN`, `+12V_SW`, `+3V3`, `GND`; per-instance net names come from the sheet instance path, not typed.

## 2. Hierarchy

Facts from KiCad (all [P], https://docs.kicad.org/9.0/en/eeschema/eeschema.html, "Hierarchical schematics"):

- One root sheet; sub-sheets of the root or of other sub-sheets; "Sheets can be included in a hierarchy multiple times". The manual says hierarchical drawing "improves schematic legibility and reduces repetitive drawing".
- Categories: simple (each sheet once), complex (some sheets instantiated multiple times), flat (no sheet pins, pages only). Demo `complex_hierarchy` uses two sheet symbols pointing at one file with unique sheet names.
- Sheet name must be unique and forms the net path (local label `net1` in `sheet1` becomes `/sheet1/net1`). Same filename on several sheet symbols = one circuit instantiated per use; an edit applies to all. Sharing sheet files between projects is explicitly not recommended.
- Interface: a hierarchical label inside the child must have a same-named sheet pin on the parent's sheet symbol. A "Sync Sheet Pins" dialog exists. ERC Error: "Mismatch between hierarchical labels and sheet pins".
- File format: sheet pin types are `input`, `output`, `bidirectional`, `tri_state`, `passive`; name must match the label exactly. Instances are keyed by a UUID path from the root; each symbol carries per-project, per-path references. [P] https://dev-docs.kicad.org/en/file-formats/sexpr-schematic/
- Sheet attributes (exclude from BOM / board / simulation, do not populate) are inherited by every symbol in the sheet.
- IPC-2612 sections 9.4 "Schematic Concepts for Hierarchical Descriptions" and 9.5 "Variant Design" exist; content paywalled. [P] https://www.ipc.org/TOC/IPC-2612.pdf

### Proposed tree for UpBox (design proposal for owner review; instance counts other than Power Output x6 are placeholders)

```
root (block-diagram level: connectors + sheet symbols only)
 |- connectors            types chosen here (J_*), pins wired to sheet pins
 |- power_input           input protection / hot-swap, +12V_IN distribution
 |- rails                 +5V, +3V3 regulators
 |- mcu                   STM32G0B1, clock, reset, boot, SWD, USB
 |- power_output  x6      one file, six sheet symbols (Power_Output_1..6)
 |- dew_channel   xN      one file, N symbols
 |- stepper_channel x3    one file (TMC2209 + home input)
 |- flat_panel_port       servo signal, Light Output, servo-rail current sense
 |- sensors               Ambient Sensor and Dew Probe inputs
```

Depth: root plus one level is enough; add a third level only when a sheet no longer fits one page readably. No source gives a depth limit; this is judgement.

Interface conventions (proposal):

- Sheet pins carry only what crosses the block: supply in, switched out, control, diagnostics. GND is a power symbol, not a pin.
- Pin names are generic inside the child (`IN`, `DEN`, `SENSE`, `OUT`); the root attaches concrete nets. KiCad's rule that a net takes its name from the highest-level label lets root names win.
- Pins on the sheet symbol: inputs on the left, outputs on the right, mirroring signal flow.
- No global labels for per-instance signals; they would join all instances.

## 3. Standards: what they require

| Standard | Public facts | Relevance |
|---|---|---|
| **IPC-2612** (2010) | Scope: documenting electronic diagrams that define electrical interconnectivity; schematics, logic diagrams; hard copy and electronic. Purpose: consistent naming, attributes and documentation so schematics carry what inspection, hardware realisation, software development and design reuse need. A schematic should define, when applicable, critical layout areas, shielding, grounding and power distribution requirements, test point allocation and pre-assigned connector locations. Classification per IPC-2611. Full text paywalled; **requirement wording not read**. https://www.ipc.org/TOC/IPC-2612.pdf | Highest. Only standard with sections on net naming, bypass caps, junctions, descriptive text and hierarchy. Table 3-1 ("completeness mode") suggests tiers; unreadable. |
| **IPC-2612-1** (2010) | Scope: generation of schematic and logic symbols: pin assignment, pin description, grid, pin grouping, reference designator placeholders, type designations; Appendix A reference designations. https://www.ipc.org/TOC/IPC-2612-1.pdf | Symbol authoring (library work), not sheet drawing. |
| **IEEE 315-1975 (ANSI Y32.2)** | "List of graphic symbols and class designation letters"; compatible with IEC Publication 117; grid-based. Inactive-Reserved since 2019-11-07. https://standards.ieee.org/ieee/315/515 | Source of class letters and symbol shapes. KiCad's libraries follow common practice, not certified conformance. |
| **IEC 60617** | Database of about 1900 graphical symbols (parts 2-13), subscription access. https://webstore.iec.ch/publication/2723 ; coverage via https://www.sis.se/en/produkter/standardization/graphical-symbols/public-information-symbols-signs-plates-labels/iec60617/ | Symbol shapes only; no layout rules. Not CI-enforceable. |
| **ASME Y14.44-2008 (R2024)** | Formation and application of reference designations; three methods (unit numbering, location numbering, location coding); designations must not repeat within an equipment or system; replaces IEEE 200-1975, which IEEE lists as Inactive-Withdrawn. https://www.asme.org/codes-standards/find-codes-standards/reference-designations-for-electrical-and-electronics-parts-and-equipment ; https://standards.ieee.org/standard/200-1975.html | Unit numbering (R1, R2 ...) is what KiCad does. The one hard rule worth enforcing: unique references. |
| **IEC 61082-1** (2014, 3rd ed.) | Horizontal standard: general rules for presenting information in documents and specific rules for diagrams, drawings and tables in electrotechnology; applies only where referenced. https://reference.globalspec.com/ref/3889381/iec-61082-1-2014 [S: catalogue listing; IEC page not opened] | Industrial/electrotechnical documents; not binding for PCB schematics. |
| **IEC 81346-1:2022** | General principles for structuring systems and information about them; unambiguous reference designations in any technical area; horizontal publication. https://webstore.iec.ch/en/publication/64021 | System-level. Overkill for one PCB; not recommended. Hierarchical sheet names serve the same purpose informally. |

Bottom line: no freely readable standard imposes layout rules. Adopt the owner's rules as a **project style guide that cites IPC-2612 headings as the topics covered**, not as "IPC-2612 compliant". Buying IPC-2612 and -1 is the step that would turn the style guide into a compliance claim.

## 4. Embedded per-sheet design notes

Supported in KiCad (all [P], https://docs.kicad.org/9.0/en/eeschema/eeschema.html unless noted):

- **Title block** (Page Settings): Title, Issue Date, Revision, Company, Comment1-9. "Export to other sheets" propagates a field to all sheets. The date is not auto-updated. `Sheet X/Y` is automatic.
- **Text boxes**: bordered, wrapped, multi-line, formattable; can hold `${...}`; searchable in the Search panel.
- **Tables**: supported (KiCad 9) for requirement or parameter lists.
- **Variables** usable in schematic text, labels, sheet fields, symbol fields and drawing sheet fields: `${TITLE}`, `${REVISION}`, `${ISSUE_DATE}`, `${COMPANY}`, `${COMMENT1}`..`${COMMENT9}`, `${SHEETNAME}`, `${SHEETPATH}`, `${SHEETFILE}`, `${#}`, `${##}`, `${PROJECTNAME}`, `${CURRENT_DATE}`, plus project variables from Schematic Setup. ERC "Unresolved text variable" is an Error.
- **Sheet fields**: arbitrary custom fields on the sheet symbol, optionally shown on the parent, readable inside the sheet via `${fieldname}`; variables in a sheet field refer to that sheet, not its parent.
- A symbol field can be read as `${REF:FIELD}`, so a note can quote a part value and stay in sync.

Consequence for multi-instance sheets: note text lives in the shared `.kicad_sch`, so it is identical for all six Power Outputs. Per-instance differences (channel number, connector) go in sheet fields on each sheet symbol.

### Proposed note block (text box at the top of every sheet)

```
+--------------------------------------------------------------+
| POWER OUTPUT  (power_output.kicad_sch)       Rev ${REVISION} |
| Purpose  : one switched, metered 12V Power Output            |
| Status   : DRAFT | REVIEW | RELEASED                         |
| Reqs     : REQ-PWR-001, REQ-PWR-003 ...                      |
| Interface: in  +12V_IN IN0 IN1 DEN DSEL                      |
|            out OUT0 OUT1 SENSE                               |
| Key refs : BTS7008-2EPA datasheet Rev 1.21 ch.10 Table 24    |
+--------------------------------------------------------------+
```

I found no published company practice of embedded notes with requirement IDs, so this is a proposal built on IPC-2612 headings "Net Note Descriptions" (9.1), "Descriptive Text" (9.2), "Component Attributes" (9.3), whose contents are paywalled. Requirement IDs should reference `docs/requirements/` IDs. Generator-relevant: keep each sheet's note text as one string in generator source so it is reviewed as code, and CI-check that every sheet file contains a note with the required headings.

## 5. KiCad 8/9 specifics a generator must respect

1. **One sheet file, many sheet symbols**; unique sheet name per symbol, same filename. References are stored per instance path (symbol `instances` > project > path > reference). A generator must write correct instance paths and unique references, or ERC reports duplicate or unannotated symbols. [P] https://dev-docs.kicad.org/en/file-formats/sexpr-schematic/
2. **Sheet pins match hierarchical labels by exact name**; types input/output/bidirectional/tri_state/passive. Mismatch is an ERC Error. [P]
3. **No power symbols for per-instance rails**: global by value. [P]
4. **Net names in sub-sheets are path-prefixed** (`/Power_Output_3/...`); downstream scripts must not hard-code them. [P]
5. **Sheet attributes inherit** to symbols: DNP / exclude flags on a sheet apply to everything in it. [P]
6. **Grid**: pins and wire ends on the connection grid (default 50 mil) or ERC warns. [P]
7. **ERC severities are per project**; CI must pin the configuration it relies on (notably four-way junction, default Ignore). [P]
8. **PWR_FLAG / power-output pins** are needed on rails entering from connectors. [P]
9. **Text variables must be defined in Schematic Setup** before use; undefined ones are ERC Errors. [P]
10. **Stale instance data**: forum reports leftover instances after deleting sheets or opening a sub-sheet standalone. [S] https://forum.kicad.info/t/reference-to-other-project-in-the-kicad-sch-v8/48876 (snippet only). A generator should regenerate whole files, never patch.
11. Which code-first tool can emit multi-instance hierarchical sheets with correct instance paths was **not researched**; verify before choosing.

## 6. Worked examples

### 6a. One Power Output sheet (BTS7008)

Values are Infineon's suggested values, BTS7008-2EPA datasheet Rev. 1.21, Chapter 10, Table 24 (https://www.infineon.com/assets/row/public/documents/10/49/infineon-bts7008-2epa-datasheet-cn.pdf). The wiring figure (Figure 1 / Figure 43) is an image I could not render. **The topology below follows the pin table and the stated purposes and must be checked against the figure before release.**

Pins (Table 2): EP = VS, 1 GND, 2 and 6 IN0/IN1, 3 DEN, 4 IS (SENSE), 5 DSEL, 7 and 11 n.c., 8-10 and 12-14 OUT. Unused DEN, DSEL and n.c. pins: connect via 10 k to GND or module ground (Table 2).

| Ref (proposal) | Value | Datasheet purpose | Scope (inferred) |
|---|---|---|---|
| RIN | 4.7 k | MCU protection (overvoltage, reverse polarity); switches output off on loss of ground | per input |
| RDEN | 4.7 k | same | per package |
| RDSEL | 4.7 k | same | per package |
| RPD | 47 k | output pull-down: tells open load from short to VS in OFF diagnosis | per output |
| ROL | 1.5 k | output pull-up for open-load-in-OFF diagnosis | per output |
| T1 | BC 807 | switches battery voltage for open-load-in-OFF diagnosis | per output |
| COUT | 10 nF | ESD and BCI protection of output | per output |
| CVS | 100 nF | filters spikes on the battery line | per package |
| CVSGND | 47 nF | buffer for fast transients | per package |
| DZ2 | 33 V TVS | overvoltage and loss of battery with inductive load | per package |
| CVS2 | value not in text layer | buffer capacitor at the VBAT connector; datasheet recommends a PCB placeholder | connector level (root) |
| RSENSE | 1.2 k | SENSE resistor | per package |
| RIS_PROT | 4.7 k | protection of IS pin | per package |
| DZ1 | 7 V zener | MCU protection; tune to MCU | per package |
| RADC | 4.7 k | ADC input protection; RADC x CSENSE > 1 us recommended | per package |
| CSENSE | 220 pF | SENSE filtering | per package |
| RGND | 47 ohm | overvoltage and loss-of-battery protection | per package |

Open decision: the -2EPA has two channels, so "per package" parts exist once per two Power Outputs. Options: (a) sheet = one package, three instances give six outputs, interface carries IN0, IN1, OUT0, OUT1 (matches the datasheet circuit one to one, but "x6" becomes x3); (b) sheet = one channel using a single-channel part, if a stocked variant exists (check LCSC per ADR 0005); (c) sheet = one channel with package-level parts duplicated (wasteful, not recommended). The project's actual BTS7008 variant is not stated in the ADRs.

Sketch for option (a). Flow left to right, +12V on top, GND at bottom:

```
 [ NOTE BOX: purpose / reqs / status / interface ]

 +12V_IN (pin) ----+--------------+-----------+------+
                   |              |           |      |
                CVS 100n    CVSGND 47n    DZ2 33V   (to ROL/T1 emitters)
                   |              |           |
                  GND            GND         GND
                   |
 IN0  (pin) --[RIN 4.7k]--- IN0 ---+----------------+
 IN1  (pin) --[RIN 4.7k]--- IN1 ---+  U1 BTS7008-2EPA |
 DEN  (pin) --[RDEN 4.7k]-- DEN ---+  VS(EP)  GND    |---- OUT0 ---+--[COUT 10n]--GND  --> OUT0 (pin)
 DSEL (pin) --[RDSEL 4.7k]- DSEL --+          IS     |             +--[RPD 47k]---GND
                                   +---------+------+             +--[ROL 1.5k]--T1--+12V_IN
                                             |  |
                                   [RGND 47R]|  +-- OUT1 ---- (same group as OUT0)   --> OUT1 (pin)
                                             |
                                            GND
 IS -- [RSENSE 1.2k] -- GND
    -- [RIS_PROT 4.7k] --+-- [RADC 4.7k] --> SENSE (pin)
                         +-- CSENSE 220p -- GND ;  DZ1 7V -- GND
```

Rules applied: input resistors sit directly between hierarchical pin and IC pin; supply capacitors and TVS hug the VS pin; each output's passives are grouped on the right next to that output; protection networks stay local, GND is the only power symbol except the rail pin; inputs left, outputs right. Hierarchical pins: `+12V_IN` (in), `IN0`, `IN1`, `DEN`, `DSEL` (in), `OUT0`, `OUT1`, `SENSE` (out). The root names each OUT net, for example `+12V_SW` per channel connector. The ground-side topology (which pins RGND, RSENSE and DZ1 really connect to) is exactly what must be confirmed from Figure 43.

### 6b. A voltage regulator sheet

Illustrative. Part and values are placeholders for a generic LDO or buck module; capacitor values and types come from the chosen part's datasheet.

```
 [ NOTE BOX ]
 +12V_IN (pin)                    U2                          +3V3 (pin)
 ----+----------+----------------+--VIN        VOUT--+----------+-----------+--->
     |          |                |       EN o-------|          |           |
   C_in      C_in_hf              |       GND        |        C_out     C_out_hf
  (bulk)    (100n at pin)         +---------+--------+       (bulk)    (100n at pin)
     |          |                          |                    |           |
    GND        GND                        GND                  GND         GND
```

Rules: input caps adjacent to VIN, output caps adjacent to VOUT, each joined to the pin by a short wire and to a GND symbol directly below; no label between pin and cap; enable or feedback networks drawn beside their pin; the small high-frequency cap sits closest to the pin, the bulk cap beyond it (convention). TI's layout text asks for the capacitor closest to IN and GND with minimum loop (https://www.ti.com/document-viewer/TPS25925/datasheet/layout); the schematic makes that intent visible by adjacency.

For the MCU: one 100 nF per VDD pin drawn next to that pin on the `mcu` sheet, plus bulk and any VDDA filtering per the STM32G0B1 datasheet (not researched here).

## 7. Candidate rules

Tags: [readability] [hierarchy] [notes] [naming] [standard]. Mark: CI = CI-checkable, HR = human review.

**Hierarchy**
1. [hierarchy] The root sheet contains only connectors, sheet symbols and their interconnect, no discrete passives or ICs. CI (no R, C, L, D, Q, U on root).
2. [hierarchy] Every functional block (MCU, power input, rails, Power Output, Dew Channel, Stepper Channel, Flat Panel Port, sensors) is its own sheet file. HR.
3. [hierarchy] A block repeated N times is one sheet file instantiated N times, never copy-pasted. CI (instance count matches spec; no duplicate sheet files with identical content).
4. [hierarchy] Connectors are placed on the root sheet and their type is fixed there. CI (all `J*` symbols on root).
5. [hierarchy] Every sheet pin matches exactly one hierarchical label and vice versa. CI (ERC mismatch = Error).
6. [hierarchy] Sheet pins sit by direction: inputs on the left edge, outputs on the right edge of the sheet symbol. CI.
7. [hierarchy] Per-instance nets cross sheets only through hierarchical pins, never global labels or non-GND power symbols. CI (allow-list for global labels and power symbols in repeated sheets).
8. [hierarchy] Hierarchy depth is at most root plus two levels; a third needs a recorded reason. CI.
9. [hierarchy] Each sheet fits one page at its paper size with nothing outside the border. CI (bounding box).
10. [hierarchy] The interface listed in a sheet's note equals its actual hierarchical labels. CI (diff).

**Notes**
11. [notes] Every sheet file contains a text box with Purpose, Requirements, Status, Interface and Key refs. CI (text box with the five headings).
12. [notes] Requirement IDs in a note exist in `docs/requirements/`. CI.
13. [notes] Status is DRAFT, REVIEW or RELEASED; a RELEASED sheet passes ERC with zero warnings. CI.
14. [notes] Revision and date come from title-block variables (`${REVISION}`, `${ISSUE_DATE}`), not typed text. CI (grep).
15. [notes] Per-instance differences live in sheet fields on the parent's sheet symbol, not in shared sheet text. CI (field presence) / HR.
16. [notes] Part values quoted in notes use `${REF:FIELD}` instead of retyped numbers. CI (regex for number+unit in notes) / HR.
17. [notes] A key calculation is a short formula plus a datasheet reference (revision, table or section). HR.

**Readability**
18. [readability] Signal flow runs left to right: inputs left, outputs right. HR.
19. [readability] Higher-voltage rails are drawn above, ground below. HR.
20. [readability] All symbol pins and wire ends lie on the 50 mil connection grid. CI (ERC off-grid raised to Error).
21. [readability] No four-way junction exists; use two T-junctions. CI (ERC four-connection check set to Error).
22. [readability] Every wire-to-wire connection has a junction dot, and crossings without a dot are unconnected. CI (generator-side geometry check).
23. [readability] No wire passes through a symbol body or over an unrelated pin. CI (geometry check on parsed file).
24. [readability] Labels do not overlap each other or symbols, and label text is horizontal. CI (bounding boxes).
25. [readability] Passives of a stage sit in one cluster next to their active part, and no passive of a stage is on another sheet. HR.
26. [readability] Each decoupling capacitor is on its IC's sheet, adjacent to the pin it serves, joined to that supply net by a direct wire with no intermediate label. CI (connectivity plus wire-length limit).
27. [readability] Each IC supply pin has its own decoupling capacitor drawn unless the datasheet says to share. CI (per-pin check) / HR.
28. [readability] Use a wire inside a functional group, a local label for a net leaving the group, a hierarchical label at the sheet boundary. HR.
29. [readability] Wires longer than a set limit (proposed 100 mm at print scale) become labelled nets. CI.
30. [readability] Pin numbers are visible on ICs and connectors. CI (symbol field visibility).
31. [readability] Unused pins carry a no-connect flag or the datasheet-mandated termination (for example 10 k to GND on unused BTS7008 DEN, DSEL, n.c.). CI (ERC unconnected pin) / HR (termination).
32. [readability] Every symbol shows reference and value; passives show unit and, for capacitors, voltage rating and dielectric where relevant. CI (fields non-empty and visible).
33. [readability] Symbols are rotated or mirrored only when flow requires it. HR.

**Naming**
34. [naming] Reference designators are unique and every symbol is annotated. CI (ERC Error).
35. [naming] Reference prefixes use standard class letters (R, C, L, D, Q, U, J, F, Y, TP, SW). CI (allow-list).
36. [naming] Net names are meaningful uppercase tokens with underscores; no default `Net-(...)` names on nets that leave a sheet. CI.
37. [naming] Active-low signals end with `_N`. CI (regex) / HR (polarity).
38. [naming] Rails are `+<voltage>V<suffix>` such as `+12V_IN`, `+12V_SW`, `+3V3`, `+5V`; switched rails end `_SW`. CI (regex).
39. [naming] Hierarchical labels inside a repeated sheet are generic (`IN0`, `OUT0`, `SENSE`); channel-specific names are given at the root. CI.
40. [naming] No two labels differ only in case. CI (ERC similar labels raised to Error).
41. [naming] Sheet names are unique and end with the instance number (`Power_Output_1`). CI.
42. [naming] Every symbol carries manufacturer part number and LCSC part number fields, per ADR 0005. CI.

**Standard**
43. [standard] The style guide cites IPC-2612 headings for topics covered but claims no IPC-2612 compliance unless the standard is bought and checked. HR.
44. [standard] Symbols come from KiCad standard libraries (IEEE 315 / IEC 60617 style); custom symbols follow IPC-2612-1 pin-grouping topics. HR.
45. [standard] Reference designations use the unit-numbering method (ASME Y14.44) and are unique within the design. CI.
46. [standard] ERC runs in CI with a committed severity configuration; release allows zero errors and zero warnings. CI.
47. [standard] Each datasheet-derived circuit (for example the BTS7008 application circuit) cites datasheet revision and table in the sheet note. CI (field present) / HR (correctness).

## 8. Not verified from a primary source

- IPC-2612 / IPC-2612-1 content beyond scope and tables of contents (paywalled): requirement wording, completeness tiers (Table 3-1), and the bypass-capacitor, junction and hierarchy rules are unread.
- IEC 61082-1 scope came only from a catalogue listing; IEC 60617 coverage and symbol count from search summaries of national-body and IEC listings; IEEE 200 withdrawal from a search snippet of the IEEE record.
- IEEE 315 class-letter table and Section 22 (paywalled; abstract and status only).
- ADI MT-101: official PDF timed out; only mirrors seen in search results.
- Flow direction, power-up/ground-down, functional grouping, wires versus labels, junction use, text orientation: **convention only**. Only secondary vendor material (Altium, partial; Cadence, snippet) found. The KiCad Library Conventions pages (klc.kicad.org) were blocked, so symbol pin placement rules were not read.
- Wiring topology of the BTS7008-2EPA application circuit: the figures are images I could not render; only Table 24 values and purposes were read. Per-package versus per-output scope in 6a is inference. The datasheet copy used is the Infineon Rev. 1.21 (2024-07-29) file at the URL above; the project's actual BTS7008 variant is not stated in the ADRs.
- Behaviour of `~{}` overbar net names in netlists and of `_N` handling in specific generators.
- Whether atopile, SKiDL or circuit-synth can emit multi-instance hierarchical sheets with correct instance paths and sheet fields: not researched.
- Published company practice of embedded per-sheet notes with requirement IDs: none found; section 4 is a proposal.
- KiCad behaviour was read from the v9 manual and file-format page; v8 differences were not checked.

## 9. Source list

- KiCad 9 Schematic Editor manual: https://docs.kicad.org/9.0/en/eeschema/eeschema.html [P]
- KiCad schematic file format: https://dev-docs.kicad.org/en/file-formats/sexpr-schematic/ [P]
- IPC-2612 TOC and scope: https://www.ipc.org/TOC/IPC-2612.pdf [P]
- IPC-2612-1 TOC and scope: https://www.ipc.org/TOC/IPC-2612-1.pdf [P]
- IEEE 315-1975 record: https://standards.ieee.org/ieee/315/515 [P]
- IEEE 200-1975 record: https://standards.ieee.org/standard/200-1975.html [P, via search snippet]
- ASME Y14.44: https://www.asme.org/codes-standards/find-codes-standards/reference-designations-for-electrical-and-electronics-parts-and-equipment [P]
- IEC 81346-1:2022: https://webstore.iec.ch/en/publication/64021 [P]
- IEC 60617 DB: https://webstore.iec.ch/publication/2723 [P, via search]
- IEC 61082-1 catalogue entry: https://reference.globalspec.com/ref/3889381/iec-61082-1-2014 [S]
- Infineon BTS7008-2EPA datasheet Rev. 1.21: https://www.infineon.com/assets/row/public/documents/10/49/infineon-bts7008-2epa-datasheet-cn.pdf [P]
- TI TPS25925 layout section: https://www.ti.com/document-viewer/TPS25925/datasheet/layout [P]
- ADI MT-101: https://www.analog.com/media/en/training-seminars/tutorials/MT-101.pdf [P, not retrieved]
- Altium, readable schematics: https://resources.altium.com/p/creating-elegant-and-readable-schematics [S]
- Cadence schematic ebook: https://resources.pcb.cadence.com/i/1541046/10 [S]
- KiCad forum on instances: https://forum.kicad.info/t/reference-to-other-project-in-the-kicad-sch-v8/48876 [S]

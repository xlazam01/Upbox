# REQ-SCH: Schematic rules

Status: **REVIEW** (schematic frozen at G2 #128, 2026-10-28) · Owner: MartinLaza · Created 2026-10-23

These are the rules every UpBox schematic follows. The schematic is generated from code, and the agent generating it treats each rule as a requirement. Background and sources: [`docs/research/schematic-readability.md`](../research/schematic-readability.md). Terms follow [`GLOSSARY.md`](../../GLOSSARY.md).

**SHALL** is mandatory. **SHOULD** may be broken only with a reason written in that sheet's design note. **Check** says how a rule is verified: **CI** means a script or ERC in CI, **HR** means human review at the block design-note review or gate G2.

## 1. Hierarchy

| ID | Rule | Check |
|---|---|---|
| SCH-HIE-01 | The design SHALL be hierarchical, with one sheet per functional block (for example MCU, power input and protection, rails, Power Output, Dew Channel, Stepper Channel, Flat Panel Port, sensors). | HR |
| SCH-HIE-02 | A repeated block SHALL be one sheet file instantiated once per channel, never copied. One sheet SHALL hold exactly **one channel**, even when the part has several channels, so any channel count (including odd) stays possible. | CI |
| SCH-HIE-03 | The root sheet SHALL contain only panel parts (connectors and panel switches), sheet symbols and their interconnect. No passives or ICs. | CI |
| SCH-HIE-04 | Connectors SHALL sit on the root sheet. Connector types are chosen there, never inside a block. | CI |
| SCH-HIE-05 | Every sheet pin SHALL match exactly one hierarchical label, and vice versa. | CI (ERC) |
| SCH-HIE-06 | On a sheet symbol, input pins SHALL be on the left edge and output pins on the right edge. | CI |
| SCH-HIE-07 | Per-channel nets SHALL cross sheets only through hierarchical pins. Global labels and power symbols are allowed only for system-wide nets (`GND`, `+3V3`, `+5V`, `+12V_IN`). A per-channel rail as a power symbol would short all channels together. | CI |
| SCH-HIE-08 | The hierarchy SHOULD be at most root plus two levels. | CI |
| SCH-HIE-09 | Each sheet SHALL fit its page with nothing outside the border. | CI |

## 2. Design notes on each sheet

| ID | Rule | Check |
|---|---|---|
| SCH-NOT-01 | Every sheet SHALL carry a note text box at the top with: **Purpose**, **Requirements** (IDs), **Status**, **Interface**, **Key refs** (datasheet, revision, table or section). The notes live on the sheet, not in a separate file. | CI |
| SCH-NOT-02 | Requirement IDs in a note SHALL exist in `docs/requirements/`. | CI |
| SCH-NOT-03 | Status SHALL be `DRAFT`, `REVIEW` or `RELEASED`. A `RELEASED` sheet passes ERC with zero errors and zero warnings. | CI |
| SCH-NOT-04 | The Interface list in the note SHALL equal the sheet's actual hierarchical labels. | CI |
| SCH-NOT-05 | Revision and date SHALL come from title-block variables (`${REVISION}`, `${ISSUE_DATE}`), not typed text. | CI |
| SCH-NOT-06 | Per-instance data (channel number, connector) SHALL be sheet fields on the parent's sheet symbol, because the note text is shared by all instances. | CI |
| SCH-NOT-07 | Part values quoted in a note SHOULD use `${REF:FIELD}` so they stay in sync. | HR |

## 3. Readability

| ID | Rule | Check |
|---|---|---|
| SCH-RDB-01 | Signal flow SHALL run left to right: inputs left, outputs right. | HR |
| SCH-RDB-02 | Higher-voltage rails SHALL be drawn above and ground below. | HR |
| SCH-RDB-03 | A stage's passives SHALL be drawn as one cluster next to their active part, on the same sheet. Example: a transistor or switch stage with its gate, bias, sense and filter parts forms one visual block. | HR |
| SCH-RDB-04 | Each decoupling capacitor SHALL be on its IC's sheet, next to the supply pin it serves, joined by a direct wire with no label in between. Each supply pin gets its own capacitor unless the datasheet says to share. The small high-frequency capacitor sits closest to the pin, and the bulk capacitor sits beyond it. | CI (connectivity, wire length) + HR |
| SCH-RDB-05 | No text (labels, references, values, notes) SHALL overlap wires, symbols or other text. Label text is horizontal. | CI |
| SCH-RDB-06 | No wire SHALL pass through a symbol body or over an unrelated pin. | CI |
| SCH-RDB-07 | No four-way junctions. Use two T-junctions, each with a junction dot. | CI (ERC raised to Error) |
| SCH-RDB-08 | All pins and wire ends SHALL be on the 50 mil grid. | CI (ERC) |
| SCH-RDB-09 | Wires connect parts within a functional group, local labels carry nets that leave the group, and hierarchical labels are used only at the sheet boundary. Wires longer than 100 mm at print scale become labelled nets. | CI (length) + HR |
| SCH-RDB-10 | Every symbol SHALL show its reference and value. Capacitors also show voltage rating, and dielectric where relevant. Pin numbers are visible on ICs and connectors. | CI |
| SCH-RDB-11 | Unused pins SHALL carry a no-connect flag or the termination the datasheet requires. | CI (ERC) + HR |
| SCH-RDB-12 | Symbols SHOULD be rotated or mirrored only when the flow requires it. | HR |
| SCH-RDB-13 | Test points SHALL be placed only on important signals (main rails, key debug signals). There is no flying-probe or bed-of-nails test, so blanket test points are not required. | HR |

## 4. Naming

| ID | Rule | Check |
|---|---|---|
| SCH-NAM-01 | Reference designators SHALL be unique and every symbol annotated (ASME Y14.44 unit numbering). | CI (ERC) |
| SCH-NAM-02 | Reference prefixes SHALL use standard class letters: R, C, L, D, Q, U, J, F, Y, TP, SW. | CI |
| SCH-NAM-03 | Net names SHALL be meaningful uppercase tokens with underscores. No auto-generated names on nets that leave a sheet. | CI |
| SCH-NAM-04 | Active-low signals SHALL end in `_N`. | CI + HR |
| SCH-NAM-05 | Rails SHALL be named `+<voltage>V<suffix>`, for example `+12V_IN`, `+12V_SW`, `+5V`, `+3V3`. Switched rails end in `_SW`. | CI |
| SCH-NAM-06 | Hierarchical labels inside a repeated sheet SHALL be generic (`IN`, `OUT`, `SENSE`). Channel-specific names are given at the root. | CI |
| SCH-NAM-07 | No two labels SHALL differ only in case. | CI (ERC) |
| SCH-NAM-08 | Sheet instance names SHALL be unique and end in the instance number (`Power_Output_1`). | CI |

## 5. Parts and symbols

| ID | Rule | Check |
|---|---|---|
| SCH-PRT-01 | Symbols SHALL be sourced in this order: **(1)** the standard KiCad library; **(2)** a generic standard-library symbol renamed to the real part (for example generic PMOS or NMOS), allowed only when package and pin numbering match the real part; **(3)** a project library, as a last resort, with the reason recorded in the sheet note. | CI (library origin) + HR (pin match) |
| SCH-PRT-02 | Every symbol SHALL carry manufacturer part number and LCSC part number fields (ADR 0005). | CI |
| SCH-PRT-03 | Passives SHALL default to **0402**. Capacitors on 12 V rails SHOULD be **0805** where the voltage rating or DC-bias derating needs it. Larger packages only where power or rating requires, with the reason given in the note. | CI (package allow-list) + HR |

## 6. Electrical design

| ID | Rule | Check |
|---|---|---|
| SCH-ELE-01 | Derating (standard): ceramic capacitors rated **≥ 2×** their working voltage; resistors at **≤ 50 %** of rated power; semiconductors at **≤ 80 %** of rated voltage and current, at the maximum ambient temperature. | CI (calcs) |
| SCH-ELE-02 | Every power input SHALL have reverse-polarity protection and overcurrent protection (fuse or eFuse). | HR |
| SCH-ELE-03 | Every Power Output and other switched power output SHALL be short-circuit protected. | HR |
| SCH-ELE-04 | The USB port SHALL have ESD protection. | HR |
| SCH-ELE-05 | The cabled I2C to the Ambient Sensor SHALL have a low-capacitance ESD array. The block note states the added capacitance against the 400 pF I2C bus limit. | HR |
| SCH-ELE-06 | NTC inputs (Dew Probes) and stepper home inputs SHALL have a series resistor plus a capacitor at the MCU side, plus an ESD clamp at the connector that does not conduct at the line's highest fault voltage; its leakage is counted in the accuracy calc (#81). | HR |
| SCH-ELE-07 | Internal buses that never leave the box SHALL NOT get ESD parts. | HR |

## 7. Calculations and traceability

| ID | Rule | Check |
|---|---|---|
| SCH-CAL-01 | Each block SHALL have a contract: requirements with IDs, written before the circuit. | HR |
| SCH-CAL-02 | Component values SHALL be derived by calculations-as-code with assertions. Every input number cites its source (datasheet, revision, page or table, parameter). There is no SPICE simulation. | CI |
| SCH-CAL-03 | Datasheets used by calculations SHALL be stored in the repo. | CI |
| SCH-CAL-04 | A datasheet-derived circuit (for example an application circuit) SHALL cite the datasheet revision and figure or table in the sheet note, and its topology SHALL be checked against that figure. | CI (citation present) + HR |
| SCH-CAL-05 | A traceability table SHALL link every requirement to its check. All entries are green at gate G2. | CI |

## 8. ERC and standards

| ID | Rule | Check |
|---|---|---|
| SCH-STD-01 | ERC SHALL run in CI with a committed severity configuration. Four-way junction, off-grid and similar-label checks are raised to Error. | CI |
| SCH-STD-02 | Each generated schematic file SHALL be regenerated whole, never patched. | HR |
| SCH-STD-03 | The project SHALL NOT claim IPC-2612 compliance. These rules cite IPC-2612 topics only; the standard has not been bought and checked. | HR |

## Open points

1. **Generator (ADR 0008):** the project-owned schematic generator must implement multi-instance hierarchical sheets with correct instance paths, note text boxes and the layout rules above.
2. **Maximum ambient temperature** for derating (SCH-ELE-01) is not defined yet. It belongs in the system requirements.
3. **Power Output switch part:** decided in ADR 0007 (BTS7008-1EPP, single channel). SCH-HIE-02 holds regardless.
4. **Sheet tree and instance counts** get fixed at G1 from the feature list.

# Block contracts: what they are and why

A reusable note on how this project specifies hardware blocks. It doesn't depend on UpBox, so copy it into the next project as is.

## In one sentence

A **block contract** is the spec of **one block** (one schematic sheet), written **before the circuit** as numbered, checkable promises at the block's boundary. It says what the block guarantees to its neighbours and under which conditions, not how the circuit achieves it.

The name comes from *design by contract* in software: a function's signature plus its preconditions and postconditions. The block's interface is the signature. The "decided inputs" are the preconditions. The requirements are the postconditions.

## How it differs from the other documents

| Document | Scope | Answers | UpBox example |
|---|---|---|---|
| System requirements | The whole product | What the product must do | "8 switched outputs, each metered" |
| ADR | One decision | Why we chose X over Y | [ADR 0007](../adr/0007-single-channel-bts7008-1epp-for-all-switched-outputs.md): BTS7008-1EPP on every output |
| **Block contract** (`REQ-<block>`) | One block or sheet | What *this block* promises at its pins, with numbers and a check per line | [REQ-PO](../requirements/REQ-PO-power-output.md) |
| Traceability (`TRACE-<block>`) | One block | Which check proves each contract line | [TRACE-PO](../requirements/TRACE-PO.md) |
| Calculations as code | One block | The numbers that prove the chosen parts meet the contract | `hw/calc/power_output.py` |
| Design note (on the sheet) | One sheet | A short summary pointing at the contract IDs | Note box on `power_output.kicad_sch` |
| Style rules | Every sheet | How a schematic must be drawn | [REQ-SCH](../requirements/REQ-SCH-schematic-rules.md) |

So the system requirements are split into per-block contracts. Each block is designed against its contract, and each contract line is then verified three ways: by calculation, by CI, and by measurement at bring-up.

## What a contract contains

1. **Header:** status (`DRAFT` / `REVIEW` / `RELEASED`), owner, date, and the issue it belongs to.
2. **Decided inputs:** facts the block takes as given: chosen parts (with ADR links), supply range, maximum ambient, firmware behaviour it relies on. If one of these changes, the contract has to be reviewed again.
3. **Interface:** every hierarchical pin with its direction and meaning. This is the part neighbouring blocks and firmware read.
4. **Requirements:** one table row per promise, with an ID (`PO-01`), one SHALL sentence with a number, and the **check** that verifies it:
   - **CALC**: an assertion in the calculations-as-code, citing datasheet, revision, page and parameter
   - **CI**: a script or ERC rule
   - **HR**: human review at the design-note approval
5. **Bring-up:** the same lines become the measurement checklist on the real board, with expected and measured values.

## Example line

| ID | Requirement | Check |
|---|---|---|
| PO-01 | The channel SHALL carry 6 A continuous at the maximum ambient. | CALC |

The check is not "looks right". It's a calculation from the datasheet (R_DS(on) at temperature, derating) that fails CI if a part change breaks it, and a current measurement at bring-up.

## Why it's worth it

1. **The circuit is written to pass it,** like code written to pass tests. Review becomes "does it meet PO-01?" instead of "does it look right?".
2. **It drives the checks.** Every line maps to a calculation, a CI rule or a bring-up measurement, and the traceability table has to be all green at the schematic freeze gate.
3. **It's the boundary between blocks.** Firmware reads the SENSE scaling from it, and the MCU sheet reads the input levels from it. Nobody has to look inside the block.
4. **It survives part changes.** Swap the switch for its fallback, rerun the calculations, and the contract tells you at once whether the block still works.
5. **It's the bring-up checklist,** already written before the board arrives.

## Workflow per block

1. Write the contract (`DRAFT`): decided inputs, interface, requirements, check per line.
2. Human approval of the contract, which settles "is this the right block?".
3. Write the calculations-as-code that assert each CALC line, with datasheets stored in the repo.
4. Generate the schematic sheet. Its design note cites the contract IDs.
5. CI runs ERC, the schematic rule checker and the calculations. Fill in the `TRACE` table.
6. Human approval of the sheet. The contract goes to `RELEASED`.
7. Bring-up: measure each line and record expected against measured.

## Starting it in a new project

- Copy this file, plus `REQ-SCH-schematic-rules.md` if the schematic style rules apply too.
- Name contracts `docs/requirements/REQ-<BLOCK>-<name>.md` and traceability `TRACE-<BLOCK>.md`.
- Use [REQ-PO](../requirements/REQ-PO-power-output.md) with [TRACE-PO](../requirements/TRACE-PO.md) as the worked example.

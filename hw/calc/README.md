# Calculations as code

One module per block derives its component values and checks them against the block contract (SCH-CAL-02). There is no SPICE.

- Every input number is a `Param` with its source: `ds()` cites a datasheet file in [`hw/datasheets/`](../datasheets/) with revision, page, table and parameter number; `decided()` cites an ADR or issue; `assume()` marks a number with no source yet, and the report lists every one of them.
- Every check is an assertion tagged with the requirement it serves. `tests/` asserts all of them in CI, plus that every cited datasheet is in the repository (SCH-CAL-03) and every requirement ID exists in the contract.
- Part ratings come from [`hw/parts.toml`](../parts.toml).

```bash
python hw/calc/power_output.py          # report for the design note
python hw/calc/power_budget.py          # power budget report
python hw/calc/input_protection.py      # input protection report
python hw/calc/logic_power.py           # logic power report
python hw/calc/mcu.py                   # MCU report
python hw/calc/stepper.py               # Stepper Channels and motor supply report
python hw/calc/fan_output.py            # Fan Output report
python hw/calc/flat_panel.py            # Flat Panel Port report
python hw/calc/sensors.py               # Ambient Sensor and Dew Probes report
python hw/calc/storage_io.py            # EEPROM, I/O expanders and internal I2C report
python -m pytest -q hw/calc/tests       # what CI runs
```

| Module | Contract | Trace |
|---|---|---|
| `power_output.py` | [REQ-PO](../../docs/requirements/REQ-PO-power-output.md) | [TRACE-PO](../../docs/requirements/TRACE-PO.md) |
| `power_budget.py` | [REQ-PB](../../docs/requirements/REQ-PB-power-budget.md) | [TRACE-PB](../../docs/requirements/TRACE-PB.md) |
| `input_protection.py` | [REQ-IP](../../docs/requirements/REQ-IP-input-protection.md) | [TRACE-IP](../../docs/requirements/TRACE-IP.md) |
| `logic_power.py` | [REQ-LP](../../docs/requirements/REQ-LP-logic-power.md) | [TRACE-LP](../../docs/requirements/TRACE-LP.md) |
| `mcu.py` | [REQ-MCU](../../docs/requirements/REQ-MCU-controller.md) | [TRACE-MCU](../../docs/requirements/TRACE-MCU.md) |
| `stepper.py` | [REQ-ST](../../docs/requirements/REQ-ST-stepper.md) | [TRACE-ST](../../docs/requirements/TRACE-ST.md) |
| `sensors.py` | [REQ-SN](../../docs/requirements/REQ-SN-sensors.md) | [TRACE-SN](../../docs/requirements/TRACE-SN.md) |
| `fan_output.py` | [REQ-FN](../../docs/requirements/REQ-FN-fan-output.md) | [TRACE-FN](../../docs/requirements/TRACE-FN.md) |
| `flat_panel.py` | [REQ-FP](../../docs/requirements/REQ-FP-flat-panel.md) | [TRACE-FP](../../docs/requirements/TRACE-FP.md) |
| `storage_io.py` | [REQ-IO](../../docs/requirements/REQ-IO-storage-io.md) | [TRACE-IO](../../docs/requirements/TRACE-IO.md) |

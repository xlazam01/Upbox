# TODO

Status: Approved
Updated: 2026-04-12

## Pending decisions
- [ ] Lock final protection IC part numbers for HP and dew channels
- [ ] Confirm fallback part numbers and sourcing strategy for protection path
- [x] Set v1 protection policy to hardware-first (no firmware retry/latch control required)
- [x] Confirm LM5069 datasheet-threshold-based Rsense value (3 mOhm basis)
- [x] Lock exact shunt MPN for 3 mOhm, >=2W, 1%, Kelvin-compatible footprint
- [ ] Finalize HP choice: TPS1HB08A/B vs BTS7008-1EPA/2EPA by bench overcurrent/short behavior
- [x] Finalize input MOSFET choice: IPB042N10N3G primary with IPB035N10NF2SATMA1 fallback
- [ ] If PCB trace shunt variant is pursued, define calibration and acceptance test method

## Rework items
- [ ] Validate thermal and hardware auto-retry/short-circuit behavior on bench once schematic draft is available

## Verification checkpoints
- [x] Stage 1 requirements complete (backfilled from prior UpBox work)
- [x] Stage 2 architecture complete (backfilled from prior UpBox work)
- [ ] Stage 3 specification complete (pending sourcing evidence and optional PCB-trace variant decision)
- [x] Spec includes per-block alternatives comparison with pros/cons and assessment
- [x] Architecture includes functional and static decomposition views
- [x] Input protection headroom checked against worst-case aggregate load envelope
- [x] Input-path MOSFET candidate selected for LM5069-class primary architecture

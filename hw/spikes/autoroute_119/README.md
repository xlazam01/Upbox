# Autoroute runs (#119)

Boards from the `pcbgen --variant` runs made while tuning the staged autoroute ([#119](https://github.com/xlazam01/Upbox/issues/119), PR #235), kept as a record of the development process. Each folder has the board, project and design rules of the run, the overlay it ran with (`variant.toml`), KiCad's DRC report (`drc.json`) and the router's congestion map. The schematics are left out: they are the ones in `hw/base_unit` at the time.

| Run | Date | Open | What changed |
|---|---|---|---|
| `route1` | 2026-10-31 | 55 | First rough single pass with outer GND pours, before staging and the later rules. Not comparable with the rest. |
| `routed3` | 2026-11-01 | 108 | Staged route, 8 passes, no optimizer (draft). |
| `routed` | 2026-11-01 | 84 | Staged route with `board.toml` settings, 30 passes. The baseline. The board is MartinLaza's hand-finishing snapshot of 2026-11-01 20:42; `drc.json`, `check.log` and `opens.png` are from the router's output before the hand edits. |
| `jlcmin` | 2026-11-02 | 80 | Signals at JLC minimums: 0.127 mm track and clearance, 0.45/0.2 mm router vias (`[rules] signal_via`). Spine J14 passes, corners 17 → 9, L1-only violations 3 → 7. Not adopted. |
| `pinface` | 2026-11-03 | 92 | 17 MCU pins moved so they face their targets (`swaps.json`, from `facing.py`). MCU opens 24 → 27. Reverted: the opens are blocked by pours and escapes, not by pin side. |

- `opens.png`: open connections grouped by block pair, with the L3 spine windows and islands (`chanmap.py`).
- `routing-corridors-119.png`: the proposed L4 buses B1/B2 and L3 channels C1/C2.
- `pin-facing-119.png`: the pin-facing swaps tried in `pinface`.

Scripts, run from the repo root with KiCad's Python:

```
PY="C:/Program Files/KiCad/10.0/bin/python.exe"
"$PY" hw/spikes/autoroute_119/checkonly.py hw/base_unit <variant.toml> <variant dir>        # pcbgen --check on a routed variant
"$PY" hw/spikes/autoroute_119/opens.py <variant dir>/out/drc.json <variant dir>/base_unit.kicad_pcb
"$PY" hw/spikes/autoroute_119/chanmap.py hw/base_unit <variant dir> opens.png opens.json
"$PY" hw/spikes/autoroute_119/facing.py hw/base_unit/base_unit.kicad_pcb facing.json [--probe-step]
```

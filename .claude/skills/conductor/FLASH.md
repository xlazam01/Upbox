# Flash the prototype

MartinLaza decided on 2026-12-24: "update the conductor instuctions so you can flash it as needed when there is no cofniglict from subagents". So flash without asking when a bench step needs it and all of this holds:

- The commit has a spec `pass` and both verdicts for the current change, or it is on `main`. Build it from a clean checkout of exactly that commit.
- No agent, builder or other session uses the prototype or its COM port, and MartinLaza is not in the middle of a bench step with it.
- The bench supply is off (`bench-psu`, `status`).

Save the settings with `upbox.py list` before, compare them after, and say in the next message which commit the box now runs. If a condition does not hold or cannot be checked, ask. Only the conductor flashes, never a builder or an agent. Switching on 12 V still needs a yes each time: only MartinLaza sees the wiring.

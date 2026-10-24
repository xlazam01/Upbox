#!/bin/sh
# ERC + SVG + netlist export with KiCad 10 CLI. Run from hw/spike/skidl.
KICAD_CLI="C:/Program Files/KiCad/10.0/bin/kicad-cli.exe"
cd "$(dirname "$0")/out" || exit 1
mkdir -p ../render
"$KICAD_CLI" sch erc upbox_spike.kicad_sch -o ../erc.rpt --severity-all
"$KICAD_CLI" sch export svg upbox_spike.kicad_sch -o ../render
"$KICAD_CLI" sch export netlist upbox_spike.kicad_sch -o ../kicad_export.net --format kicadsexpr
"$KICAD_CLI" sch export netlist upbox_spike.kicad_sch -o ../kicad_export.xml --format kicadxml
tail -4 ../erc.rpt
grep -o "^\[[a-z_]*\]" ../erc.rpt | sort | uniq -c
ls ../render

# verify: build, ERC, SVG, PNG, netlist (Windows PowerShell)
Set-Location $PSScriptRoot
.venv\Scripts\python build.py
$k = "C:\Program Files\KiCad\10.0\bin\kicad-cli.exe"
Set-Location project
New-Item -ItemType Directory -Force ..\render | Out-Null
& $k sch erc --severity-all --format report -o ..\erc.rpt upbox_spike.kicad_sch
& $k sch export svg -o ..\render upbox_spike.kicad_sch
& $k sch export pdf -o ..\render\all.pdf upbox_spike.kicad_sch
& $k sch export netlist --format kicadxml -o ..\netlist.xml upbox_spike.kicad_sch
Set-Location ..
.venv\Scripts\python topng.py render\all.pdf render\sheet root power_output_1 power_output_2
Remove-Item render\all.pdf

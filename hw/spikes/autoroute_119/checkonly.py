"""pcbgen --check on an existing variant folder, without re-copying it. usage: checkonly.py project variant.toml vdir"""
import os, sys
sys.path.insert(0, "hw/tools/pcbgen")
import check, config
project, variant, vdir = sys.argv[1:4]
cfg = config.load(project, variant); cfg["_variant"] = True
sys.exit(check.run(os.path.join(vdir, "base_unit.kicad_pcb"), cfg, os.path.join(vdir, "base_unit.kicad_sch"), os.path.join(vdir, "out"), unrouted=False))

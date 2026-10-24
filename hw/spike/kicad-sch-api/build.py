"""Regenerate the whole project: python build.py  (deterministic, always rewrites every file)."""
import pathlib
import shutil

import helpers as h
import power_output
import root

HERE = pathlib.Path(__file__).parent
OUT = HERE / "project"
PROJECT = "upbox_spike"


def main():
    if OUT.exists():
        shutil.rmtree(OUT)
    OUT.mkdir()
    libs = HERE / "scratch" / "syms"
    h.build_libs(libs, {
        "Device": [("Device", s) for s in ("R", "C", "D_Zener")],
        "Connector_Generic": [("Connector_Generic", s) for s in ("Conn_01x02", "Conn_01x07")],
        "power": [("power", s) for s in ("+12V", "GND", "PWR_FLAG")],
        "UpBox_Parts": [("Power_Management", "BTS7004-1EPP")],
    }, renames={"UpBox_Parts": ("BTS7004-1EPP", "BTS7008-1EPP")})

    ch = power_output.build(PROJECT)
    ch.sch.save(str(OUT / "power_output.kicad_sch"))
    rt = root.build(PROJECT)
    rt.sch.save(str(OUT / f"{PROJECT}.kicad_sch"))
    root.postprocess(OUT, PROJECT, ch, rt)
    root.write_project_files(OUT, PROJECT, libs)


if __name__ == "__main__":
    main()

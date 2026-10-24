"""Workaround: circuit-synth 0.12.1 only reads KiCad <=9 flat <Lib>.kicad_sym files.
KiCad 10 ships <Lib>.kicad_symdir/<Symbol>.kicad_sym. Merge the needed libs into flat
files under ./symlibs (gitignored, regenerable) and point KICAD_SYMBOL_DIR there."""
import pathlib
import sys

SRC = pathlib.Path("C:/Program Files/KiCad/10.0/share/kicad/symbols")
DST = pathlib.Path(__file__).parent / "symlibs"
LIBS = ["Device", "Connector_Generic", "Power_Management"]


def main():
    DST.mkdir(exist_ok=True)
    for lib in LIBS:
        parts = []
        for f in sorted((SRC / f"{lib}.kicad_symdir").glob("*.kicad_sym")):
            txt = f.read_text(encoding="utf-8")
            # keep everything between the header and the final ")"
            start = txt.index("\t(symbol ")
            parts.append(txt[start:txt.rstrip().rfind(")")])
        out = ("(kicad_symbol_lib\n\t(version 20251024)\n\t(generator \"flatten_libs\")\n"
               + "".join(parts) + ")\n")
        (DST / f"{lib}.kicad_sym").write_text(out, encoding="utf-8", newline="\n")
        print(lib, len(parts))


if __name__ == "__main__":
    sys.exit(main())

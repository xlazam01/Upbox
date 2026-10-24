"""PDF (kicad-cli) -> one PNG per sheet using pymupdf (pip, venv only)."""
import sys
import fitz

pdf, prefix = sys.argv[1], sys.argv[2]
names = sys.argv[3:]
doc = fitz.open(pdf)
for i, page in enumerate(doc):
    page.get_pixmap(dpi=130).save(f"{prefix}-{names[i] if i < len(names) else i}.png")

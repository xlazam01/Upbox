import sys, fitz
for src, dst in zip(sys.argv[1::2], sys.argv[2::2]):
    d = fitz.open(src)
    p = d[0].get_pixmap(matrix=fitz.Matrix(2.5, 2.5))
    p.save(dst)

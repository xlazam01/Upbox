"""Recolour a vendor STEP model whose parts are merged into one solid: sheet metal silver, plastic black.

Some vendor models (Same Sky's SJ1-42534 jack) arrive as one solid in one colour, so KiCad shows the jack white.
This marks every face of a thin sheet (a planar face with a parallel, opposite-facing partner face 0.1-0.35 mm away,
or a bend between two coaxial cylinders that far apart) as metal and every other face as plastic, and writes a new
STEP with per-face colours, which KiCad's 3D viewer shows. Solids smaller than --small-vol (internal contacts) are
metal.

Needs OpenCASCADE's Python binding: `python -m pip install cadquery-ocp`.

    python recolor.py IN.step OUT.step [--plastic 0.08,0.08,0.08] [--metal 0.78,0.79,0.80]
"""
import argparse

from OCP.BRepAdaptor import BRepAdaptor_Surface
from OCP.BRepBndLib import BRepBndLib
from OCP.BRepGProp import BRepGProp
from OCP.Bnd import Bnd_Box
from OCP.GProp import GProp_GProps
from OCP.GeomAbs import GeomAbs_Cylinder, GeomAbs_Plane
from OCP.IFSelect import IFSelect_RetDone
from OCP.Quantity import Quantity_Color, Quantity_TOC_sRGB
from OCP.STEPCAFControl import STEPCAFControl_Writer
from OCP.STEPControl import STEPControl_AsIs, STEPControl_Reader
from OCP.TCollection import TCollection_ExtendedString
from OCP.TDocStd import TDocStd_Document
from OCP.TopAbs import TopAbs_FACE, TopAbs_REVERSED, TopAbs_SOLID
from OCP.TopExp import TopExp_Explorer
from OCP.TopoDS import TopoDS
from OCP.XCAFDoc import XCAFDoc_ColorType, XCAFDoc_DocumentTool

THIN = (0.1, 0.35)


def items(shape, kind):
    e = TopExp_Explorer(shape, kind)
    while e.More():
        yield e.Current()
        e.Next()


def box(f):
    b = Bnd_Box()
    BRepBndLib.Add_s(f, b, True)
    mn, mx = b.CornerMin(), b.CornerMax()
    return (mn.X(), mn.Y(), mn.Z()), (mx.X(), mx.Y(), mx.Z())


def overlap(a, b, axis):
    """Bounding boxes overlap in the two directions other than the face normal's main axis."""
    return all(a[0][i] < b[1][i] - 1e-3 and b[0][i] < a[1][i] - 1e-3 for i in range(3) if i != axis)


def describe(face):
    s = BRepAdaptor_Surface(TopoDS.Face_s(face) if hasattr(TopoDS, "Face_s") else TopoDS.Face(face))
    t = s.GetType()
    if t == GeomAbs_Plane:
        p = s.Plane()
        n, o = p.Axis().Direction(), p.Location()
        n = [n.X(), n.Y(), n.Z()]
        if face.Orientation() == TopAbs_REVERSED:
            n = [-v for v in n]
        return ("plane", n, n[0] * o.X() + n[1] * o.Y() + n[2] * o.Z())
    if t == GeomAbs_Cylinder:
        c = s.Cylinder()
        a, o = c.Axis().Direction(), c.Location()
        return ("cyl", (round(abs(a.X()), 3), round(abs(a.Y()), 3), round(abs(a.Z()), 3)),
                (round(o.X(), 2), round(o.Y(), 2), round(o.Z(), 2)), c.Radius())
    return ("other",)


def metal_faces(solid):
    faces = list(items(solid, TopAbs_FACE))
    info = [describe(f) for f in faces]
    boxes = [box(f) for f in faces]
    metal = set()
    planes = [i for i, d in enumerate(info) if d[0] == "plane"]
    for i in planes:
        ni, di = info[i][1], info[i][2]
        axis = max(range(3), key=lambda k: abs(ni[k]))
        for j in planes:
            if j <= i:
                continue
            nj, dj = info[j][1], info[j][2]
            if sum(a * b for a, b in zip(ni, nj)) > -0.999:
                continue
            gap = abs(di + dj)   # opposite normals: n.x = d_i and -n.x = d_j
            if THIN[0] <= gap <= THIN[1] and overlap(boxes[i], boxes[j], axis):
                metal.update((i, j))
    cyls = [i for i, d in enumerate(info) if d[0] == "cyl"]
    for i in cyls:
        for j in cyls:
            if j <= i:
                continue
            a, b = info[i], info[j]
            if a[1] == b[1] and THIN[0] <= abs(a[3] - b[3]) <= THIN[1] and \
                    sum((x - y) ** 2 for x, y in zip(a[2], b[2])) < 0.05 ** 2:
                metal.update((i, j))
    return faces, metal


def main():
    ap = argparse.ArgumentParser()
    ap.add_argument("inp")
    ap.add_argument("out")
    ap.add_argument("--plastic", default="0.08,0.08,0.08")
    ap.add_argument("--metal", default="0.78,0.79,0.80")
    ap.add_argument("--small-vol", type=float, default=20.0)
    a = ap.parse_args()
    rgb = lambda s: Quantity_Color(*[float(v) for v in s.split(",")], Quantity_TOC_sRGB)
    plastic, metal = rgb(a.plastic), rgb(a.metal)

    r = STEPControl_Reader()
    assert r.ReadFile(a.inp) == IFSelect_RetDone
    r.TransferRoots()
    shape = r.OneShape()

    doc = TDocStd_Document(TCollection_ExtendedString("XmlOcaf"))
    st = XCAFDoc_DocumentTool.ShapeTool_s(doc.Main())
    ct = XCAFDoc_DocumentTool.ColorTool_s(doc.Main())
    root = st.AddShape(shape, False)
    surf = XCAFDoc_ColorType.XCAFDoc_ColorSurf
    n_metal = n_plastic = 0
    for solid in items(shape, TopAbs_SOLID):
        g = GProp_GProps()
        BRepGProp.VolumeProperties_s(solid, g)
        faces, mfaces = metal_faces(solid)
        small = g.Mass() < a.small_vol
        for k, f in enumerate(faces):
            lab = st.AddSubShape(root, f)
            is_metal = small or k in mfaces
            ct.SetColor(lab, metal if is_metal else plastic, surf)
            n_metal += is_metal
            n_plastic += not is_metal
    w = STEPCAFControl_Writer()
    w.SetColorMode(True)
    w.Transfer(doc, STEPControl_AsIs)
    assert w.Write(a.out) == IFSelect_RetDone
    print(f"wrote {a.out}: {n_metal} metal faces, {n_plastic} plastic faces")


if __name__ == "__main__":
    main()

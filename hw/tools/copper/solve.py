"""DC copper solve on the cells extract.py writes (numpy, scipy). Used by run.py.

Each net's copper is a resistor grid: cell to cell on a layer at the layer's sheet resistance, layer to layer through
each via and THT barrel at its plating. The ref pads are held at 0 V; each load pad draws its current spread evenly over
its cells (negative = the current enters there). Copper not joined to a ref pad carries no current and is left out.
Gives the copper loss, the drop to each load pad, and the current per copper width (A/mm) for the maps."""
import json

import numpy as np
import scipy.sparse as sp
import scipy.sparse.csgraph as csg
import scipy.sparse.linalg as spl

RHO_20, ALPHA = 1.7241e-8, 0.00393  # annealed copper, IEC 60028 (as hw/calc/power_budget.py)
Z_MM = [0.0, 0.2104, 1.2754, 1.4858]  # JLC7628 4-layer 1.6 mm stack-up: layer heights
PLATE = 18e-6  # via barrel plating, m
NAMES = ["F.Cu", "In1.Cu", "In2.Cu", "B.Cu"]


class Board:
    def __init__(self, npz, outer_um, inner_um, t_cu):
        d = np.load(npz)
        self.meta = json.load(open(npz[:-4] + ".json"))
        self.lay, self.bar = d["layers"], d["barrels"]
        self.G = self.meta["G"]
        self.rho = RHO_20 * (1 + ALPHA * (t_cu - 20))
        self.rs = [self.rho / (t * 1e-6) for t in (outer_um, inner_um, inner_um, outer_um)]  # ohm per square
        self.nets = {}

    def net(self, name):
        if name not in self.nets:
            self.nets[name] = Net(self, name)
        return self.nets[name]


class Net:
    def __init__(self, bd, name):
        self.bd, self.name = bd, name
        k = bd.meta["nets"].index(name) + 1
        self.mask = bd.lay == k
        self.nid = -np.ones(self.mask.shape, dtype=np.int64)
        self.n = int(self.mask.sum())
        self.nid[self.mask] = np.arange(self.n)
        R, C, V = [], [], []
        for li in range(4):
            m, g = self.nid[li], 1.0 / bd.rs[li]
            for a, c in ((m[:, :-1], m[:, 1:]), (m[:-1, :], m[1:, :])):
                ok = (a >= 0) & (c >= 0)
                R += [a[ok], c[ok]]; C += [c[ok], a[ok]]; V += [np.full(ok.sum(), g)] * 2
        H, W = self.mask.shape[1:]
        br, bc, bv = [], [], []
        for x, y, c, drill in bd.bar:
            ix, iy = int(x), int(y)
            if int(c) != k or not (0 <= ix < W and 0 <= iy < H):
                continue
            have = [li for li in range(4) if self.nid[li, iy, ix] >= 0]
            for a, c2 in zip(have, have[1:]):
                r = bd.rho * (Z_MM[c2] - Z_MM[a]) * 1e-3 / (np.pi * drill * 1e-3 * PLATE)
                p, q = self.nid[a, iy, ix], self.nid[c2, iy, ix]
                br += [p, q]; bc += [q, p]; bv += [1 / r, 1 / r]
        R.append(np.array(br, dtype=np.int64)); C.append(np.array(bc, dtype=np.int64)); V.append(np.array(bv))
        A = sp.coo_matrix((np.concatenate(V), (np.concatenate(R), np.concatenate(C))), shape=(self.n, self.n)).tocsr()
        self.A = (sp.diags(np.asarray(A.sum(axis=1)).ravel()) - A).tocsr()  # Laplacian
        self.comp = csg.connected_components(self.A, directed=False)[1]

    def pix(self, pad):
        assert pad in self.bd.meta["pads"], f"{self.name}: no pad {pad} on this net"
        out = []
        for li, ps in self.bd.meta["pads"][pad].items():
            ids = self.nid[int(li)].ravel()[np.array(ps)]
            out += ids[ids >= 0].tolist()
        assert out, f"{self.name}: pad {pad} has none of the net's copper"
        return np.unique(out)

    def solve(self, ref, loads):
        """ref: pads at 0 V; loads: {pad: amps leaving the net}. Returns (result dict, A/mm array (4, H, W))."""
        refs = np.unique(np.concatenate([self.pix(p) for p in ref]))
        live = np.isin(self.comp, np.unique(self.comp[refs]))
        b, at = np.zeros(self.n), {}
        for pad, amps in loads.items():
            ids = self.pix(pad)
            assert live[ids].any(), f"{self.name}: load pad {pad} is not joined to {ref}"
            ids = ids[live[ids]]
            b[ids] -= amps / len(ids)
            at[pad] = ids
        free = live.copy(); free[refs] = False
        Af = self.A[free][:, free]
        d = np.sqrt(Af.diagonal())
        As = (sp.diags(1 / d) @ Af @ sp.diags(1 / d)).tocsr()  # Jacobi-scaled
        xs, info = spl.cg(As, b[free] / d, rtol=1e-10, maxiter=100000)
        assert info == 0, f"{self.name}: CG did not converge ({info})"
        x = np.zeros(self.n); x[free] = xs / d
        res = {"loss_W": float(x @ (self.A @ x)),
               "drop_mV": {p: round(float(-x[i].mean() * 1e3), 3) for p, i in at.items()}}
        G, rs = self.bd.G, self.bd.rs
        vol = np.zeros(self.mask.shape); vol[self.mask] = x
        J = np.zeros(self.mask.shape, np.float32)
        for li in range(4):
            m = self.mask[li]
            v = vol[li]
            dx = np.where(m[:, 1:] & m[:, :-1], v[:, 1:] - v[:, :-1], 0) / G
            dy = np.where(m[1:, :] & m[:-1, :], v[1:, :] - v[:-1, :], 0) / G
            gx = np.zeros_like(v); gy = np.zeros_like(v)
            gx[:, 1:] += dx; gx[:, :-1] += dx; gy[1:, :] += dy; gy[:-1, :] += dy
            J[li] = np.where(m, np.hypot(gx, gy) / 2 / rs[li], 0)  # V/mm over ohm/sq = A per mm of width
        return res, J

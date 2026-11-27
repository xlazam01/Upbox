"""Current-density maps for run.py: the current per copper width (A/mm, log scale) on each copper layer."""
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
import numpy as np  # noqa: E402
from matplotlib.colors import LogNorm  # noqa: E402

NAMES = ["F.Cu (L1, 1 oz)", "In1.Cu (L2, 0.5 oz)", "In2.Cu (L3, 0.5 oz)", "B.Cu (L4, 1 oz)"]
LABEL = {"J1", "Q201", "Q204", "R201", "Q202", "C207", "U1101", "U1201", "U1301", "U1401", "U1501", "J6", "J7", "J8", "J9",
         "J10", "J14", "U701", "U902", "U1801", "J13", "J16", "J11", "J12"}


def draw(meta, J, cu, title, out):
    G, X0, Y0, W, H = meta["G"], meta["X0"], meta["Y0"], meta["W"], meta["H"]
    ext = [X0, X0 + W * G, Y0 + H * G, Y0]
    fig, axs = plt.subplots(1, 4, figsize=(22, 7.2), dpi=100, facecolor="#141414")
    for li, ax in enumerate(axs):
        ax.set_facecolor("#141414")
        ax.imshow(np.where(cu[li], 1.0, np.nan), extent=ext, cmap="Greys", vmin=0, vmax=4, interpolation="nearest")
        j = np.where(cu[li] & (J[li] > 0.02), J[li], np.nan)
        im = ax.imshow(j, extent=ext, cmap="inferno", norm=LogNorm(0.05, 10), interpolation="nearest")
        for (x1, y1), (x2, y2) in meta["edge"]:
            ax.plot([X0 + x1 * G, X0 + x2 * G], [Y0 + y1 * G, Y0 + y2 * G], color="#888", lw=0.6)
        for ref, x0, y0, x1, y1 in meta["fps"]:
            if ref in LABEL:
                ax.text(X0 + (x0 + x1) / 2 * G, Y0 + (y0 + y1) / 2 * G, ref, color="#7fd3ff", fontsize=6.5,
                        ha="center", va="center")
        peak = np.nanmax(j) if np.isfinite(j).any() else 0.0
        ax.set_title(f"{NAMES[li]}   peak {peak:.1f} A/mm", color="#ddd", fontsize=10)
        ax.tick_params(colors="#888", labelsize=7)
        ax.set_xlim(ext[0], ext[1]); ax.set_ylim(ext[2], ext[3])
    cb = fig.colorbar(im, ax=axs, fraction=0.012, pad=0.01)
    cb.set_label("current per copper width, A/mm (log); gray: copper of the net carrying almost none", color="#ddd")
    cb.ax.tick_params(colors="#ddd")
    fig.suptitle(title, color="#eee", fontsize=13)
    fig.savefig(out, facecolor=fig.get_facecolor(), bbox_inches="tight")
    plt.close(fig)

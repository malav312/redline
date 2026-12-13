"""Render a DXF sheet to PNG (or SVG) on a white background.

    python -m redline.render sheets/plan_v0.dxf [-o sheets/plan_v0.png] [--dpi 200]
"""
from __future__ import annotations

import argparse
from pathlib import Path

import ezdxf
import matplotlib

matplotlib.use("Agg")
import matplotlib.pyplot as plt  # noqa: E402
from ezdxf.addons.drawing import Frontend, RenderContext  # noqa: E402
from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration  # noqa: E402
from ezdxf.addons.drawing.matplotlib import MatplotlibBackend  # noqa: E402


def render(dxf_path: str, out: str | None = None, dpi: int = 200, size=(18, 12)) -> str:
    doc = ezdxf.readfile(dxf_path)
    out = out or str(Path(dxf_path).with_suffix(".png"))
    fig = plt.figure(figsize=size)
    ax = fig.add_axes([0, 0, 1, 1])
    ctx = RenderContext(doc)
    cfg = Configuration(background_policy=BackgroundPolicy.WHITE, color_policy=ColorPolicy.COLOR)
    Frontend(ctx, MatplotlibBackend(ax), config=cfg).draw_layout(doc.modelspace(), finalize=True)
    fig.savefig(out, dpi=dpi, facecolor="white")
    plt.close(fig)
    return out


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("dxf")
    p.add_argument("-o", "--out")
    p.add_argument("--dpi", type=int, default=200)
    a = p.parse_args()
    print(render(a.dxf, a.out, a.dpi))


if __name__ == "__main__":
    main()

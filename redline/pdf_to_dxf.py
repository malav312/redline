"""Convert one page of a CAD-exported (vector) PDF into a DXF the Redline tools can read.

    python -m redline.pdf_to_dxf <plan.pdf> --page 8 -o sheets/real_p8.dxf [--ft-per-in 50]

What survives: every stroked path (lines, rectangles, curves flattened to short segments)
and every text span with its position and size. What does not: CAD layers, block
identity, ids. Paths are put on layers by stroke weight (PDF-HEAVY is usually proposed
work) and colour. Coordinates are paper inches times --ft-per-in (the sheet scale), so a
1"=50' sheet measures in feet. Read-only input for checks: nothing here is a design record.
"""
from __future__ import annotations

import argparse

import ezdxf
import fitz  # PyMuPDF

from redline.sheet import set_tag


def _layer(width: float) -> str:
    if width >= 1.6:
        return "PDF-HEAVY"
    if width >= 0.7:
        return "PDF-MEDIUM"
    return "PDF-LIGHT"


def convert(pdf: str, page_no: int, out: str, ft_per_in: float = 1.0) -> dict:
    page = fitz.open(pdf)[page_no - 1]
    h = page.rect.height
    k = ft_per_in / 72.0  # PDF points -> paper inches -> feet

    def P(pt):  # PDF y grows downward; DXF y grows upward
        return (pt.x * k, (h - pt.y) * k)

    doc = ezdxf.new("R2018")
    doc.header["$INSUNITS"] = 2 if ft_per_in != 1.0 else 1
    for name, color in (("PDF-HEAVY", 1), ("PDF-MEDIUM", 5), ("PDF-LIGHT", 8), ("PDF-TEXT", 7)):
        doc.layers.add(name, color=color)
    msp = doc.modelspace()
    counts = {"paths": 0, "segments": 0, "texts": 0}

    for d in page.get_drawings():
        if d.get("width") is None and d.get("type") == "f":
            continue  # fills only (hatches): skip
        layer = _layer(d.get("width") or 0.0)
        counts["paths"] += 1
        for item in d["items"]:
            op = item[0]
            if op == "l":
                msp.add_line(P(item[1]), P(item[2]), dxfattribs={"layer": layer})
                counts["segments"] += 1
            elif op == "re":
                r = item[1]
                pts = [P(fitz.Point(r.x0, r.y0)), P(fitz.Point(r.x1, r.y0)), P(fitz.Point(r.x1, r.y1)), P(fitz.Point(r.x0, r.y1))]
                msp.add_lwpolyline(pts, close=True, dxfattribs={"layer": layer})
                counts["segments"] += 4
            elif op == "c":  # cubic Bezier: flatten into 8 segments
                p0, p1, p2, p3 = item[1:5]
                pts = []
                for i in range(9):
                    t = i / 8
                    x = (1 - t) ** 3 * p0.x + 3 * (1 - t) ** 2 * t * p1.x + 3 * (1 - t) * t * t * p2.x + t ** 3 * p3.x
                    y = (1 - t) ** 3 * p0.y + 3 * (1 - t) ** 2 * t * p1.y + 3 * (1 - t) * t * t * p2.y + t ** 3 * p3.y
                    pts.append(P(fitz.Point(x, y)))
                msp.add_lwpolyline(pts, dxfattribs={"layer": layer})
                counts["segments"] += 8

    for block in page.get_text("dict")["blocks"]:
        for line in block.get("lines", []):
            for span in line["spans"]:
                s = span["text"].strip()
                if not s:
                    continue
                x0, y0, x1, y1 = span["bbox"]
                t = msp.add_text(s, height=max(span["size"] * 0.7 * k, 0.01), dxfattribs={"layer": "PDF-TEXT"})
                t.set_placement((x0 * k, (h - y1) * k))
                set_tag(t, src="pdf", page=page_no)
                counts["texts"] += 1

    doc.saveas(out)
    return counts


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("pdf")
    p.add_argument("--page", type=int, required=True, help="1-based page number")
    p.add_argument("-o", "--out", required=True)
    p.add_argument("--ft-per-in", type=float, default=1.0, help="sheet scale, e.g. 50 for 1\"=50' (default: paper inches)")
    a = p.parse_args()
    print(convert(a.pdf, a.page, a.out, a.ft_per_in))


if __name__ == "__main__":
    main()

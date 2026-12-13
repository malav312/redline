"""Generate the synthetic Raleigh-style utility plan with planted problems.

    python -m redline.make_sheet            # writes sheets/plan_v0.dxf

Geometry and planted problems are documented in SHEET_SPEC.md.
"""
from __future__ import annotations

import argparse
from pathlib import Path

import ezdxf
from ezdxf.enums import TextEntityAlignment

from redline.sheet import set_tag

ROOT = Path(__file__).resolve().parent.parent

LAYERS = {
    # name: (ACI colour, linetype)
    "ROW": (8, "DASHED"),
    "LOTS": (8, "CONTINUOUS"),
    "SS-MAIN": (34, "CONTINUOUS"),  # orange-brown
    "SS-MH": (34, "CONTINUOUS"),
    "SS-ESMT": (34, "DASHED"),
    "W-MAIN": (5, "CONTINUOUS"),  # blue
    "W-SVC": (5, "CONTINUOUS"),
    "W-METER": (5, "CONTINUOUS"),
    "EX-STORM": (3, "DASHED"),  # green
    "NOTES": (7, "CONTINUOUS"),
    "STAMPS": (7, "CONTINUOUS"),
    "TITLE": (7, "CONTINUOUS"),
    "ANNO": (7, "CONTINUOUS"),
    "REVISIONS": (1, "CONTINUOUS"),  # red
}

SEWER_Y = 22.0
WATER_Y = 42.0
ROW_N = 60.0
STREET_X = (0.0, 1100.0)
# Manholes: MH-2 -> MH-3 is the planted 460 ft run (max 400 for 8 in).
MANHOLES = {"MH-1": (60.0, SEWER_Y), "MH-2": (330.0, SEWER_Y), "MH-3": (790.0, SEWER_Y),
            "MH-4": (1040.0, SEWER_Y), "MH-5": (1040.0, -260.0)}
LOT_X0, LOT_W, LOT_DEPTH, N_LOTS = 150.0, 70.0, 110.0, 6
BAD_METER_LOT = 4  # meter planted 15 ft inside this lot
STORM_BOX = [(595.0, 34.0), (685.0, 34.0), (685.0, 58.0), (595.0, 58.0)]
BAD_METER_OFFSET = 15.0
WM_JOG = True  # water main jogs around the storm box to 6 ft from the sewer
SHEET_NO = "C-4.0"
ESMT_HALF_WIDTH = 10.0  # planted: 20 ft wide (min 30 for 8-16 in)


def _layers(doc):
    doc.linetypes.add("DASHED", pattern=[0.6, 0.4, -0.2], description="Dashed __ __ __")
    for name, (color, lt) in LAYERS.items():
        doc.layers.add(name, color=color, linetype=lt)


def _blocks(doc):
    mh = doc.blocks.new("MH")
    mh.add_circle((0, 0), 4.0)
    mh.add_line((-2.8, -2.8), (2.8, 2.8))
    mh.add_line((-2.8, 2.8), (2.8, -2.8))
    meter = doc.blocks.new("METER")
    meter.add_lwpolyline([(-2.5, -2.5), (2.5, -2.5), (2.5, 2.5), (-2.5, 2.5)], close=True)
    meter.add_line((-2.5, 0), (2.5, 0))


def _text(msp, s, at, h=4.0, rot=0.0, layer="ANNO", align=TextEntityAlignment.MIDDLE_CENTER):
    t = msp.add_text(s, height=h, rotation=rot, dxfattribs={"layer": layer})
    t.set_placement(at, align=align)
    return t


def build(old_note: bool = True):
    doc = ezdxf.new("R2018", setup=True)
    doc.header["$INSUNITS"] = 2  # feet
    _layers(doc)
    _blocks(doc)
    msp = doc.modelspace()

    # Right-of-way
    for i, y in enumerate((0.0, ROW_N), start=1):
        set_tag(msp.add_line((STREET_X[0], y), (STREET_X[1], y), dxfattribs={"layer": "ROW"}), id=f"ROW-{i}")
    _text(msp, "SYNTHETIC STREET  (60' PUBLIC R/W)", (230, 30), h=5)

    # Lots
    for n in range(1, N_LOTS + 1):
        x0 = LOT_X0 + (n - 1) * LOT_W
        pl = msp.add_lwpolyline([(x0, ROW_N), (x0 + LOT_W, ROW_N), (x0 + LOT_W, ROW_N + LOT_DEPTH), (x0, ROW_N + LOT_DEPTH)],
                                close=True, dxfattribs={"layer": "LOTS"})
        set_tag(pl, id=f"LOT-{n}")
        _text(msp, f"LOT {n}", (x0 + LOT_W / 2, ROW_N + LOT_DEPTH / 2), h=6, layer="LOTS")

    # Existing storm box
    box = msp.add_lwpolyline(STORM_BOX, close=True, dxfattribs={"layer": "EX-STORM"})
    set_tag(box, id="EX-STORM-1")
    _text(msp, "EX. 8'x4' STORM BOX CULVERT", (640, 64.5), h=3.2, layer="EX-STORM")

    # Sanitary sewer: segments between consecutive manholes
    ids = list(MANHOLES)
    for i, (a, b) in enumerate(zip(ids, ids[1:]), start=1):
        size = 12 if b == "MH-5" else 8
        seg = msp.add_lwpolyline([MANHOLES[a], MANHOLES[b]], dxfattribs={"layer": "SS-MAIN", "const_width": 1.2})
        set_tag(seg, id=f"SS-{i}", size_in=size, **{"from": a, "to": b})
        (ax, ay), (bx, by) = MANHOLES[a], MANHOLES[b]
        length = ((bx - ax) ** 2 + (by - ay) ** 2) ** 0.5
        if ay == by:
            _text(msp, f'{length:.0f} LF {size}" PVC SS', ((ax + bx) / 2, ay - 6), h=3.5)
        else:
            _text(msp, f'{length:.0f} LF {size}" PVC SS', (ax - 8, (ay + by) / 2), h=3.5, rot=90)
    for mid, pt in MANHOLES.items():
        ins = msp.add_blockref("MH", pt, dxfattribs={"layer": "SS-MH"})
        set_tag(ins, id=mid)
        _text(msp, mid, (pt[0], pt[1] + 8), h=3.5, layer="SS-MH")

    # Sewer easement around SS-4 (outside the ROW), planted 20 ft wide
    x = MANHOLES["MH-4"][0]
    esmt = msp.add_lwpolyline([(x - ESMT_HALF_WIDTH, 0), (x + ESMT_HALF_WIDTH, 0), (x + ESMT_HALF_WIDTH, -275), (x - ESMT_HALF_WIDTH, -275)],
                              close=True, dxfattribs={"layer": "SS-ESMT"})
    set_tag(esmt, id="ESMT-1", main="SS-4")
    _text(msp, f"{ESMT_HALF_WIDTH * 2:g}' SS ESMT", (x + 22, -140), h=3.5, rot=90, layer="SS-ESMT")

    # Water main: jogs south around the storm box, 6 ft from the sewer (planted, engineer-only)
    wm_pts = [(0, WATER_Y), (575, WATER_Y), (595, 28), (685, 28), (705, WATER_Y), (1100, WATER_Y)] if WM_JOG \
        else [(0, WATER_Y), (1100, WATER_Y)]
    wm = msp.add_lwpolyline(wm_pts, dxfattribs={"layer": "W-MAIN", "const_width": 1.0})
    set_tag(wm, id="WM-1", size_in=8)
    _text(msp, '8" DIP WATER MAIN', (130, WATER_Y + 5), h=3.5, layer="W-MAIN")

    # Services and meters
    for n in range(1, N_LOTS + 1):
        cx = LOT_X0 + (n - 1) * LOT_W + LOT_W / 2
        my = ROW_N + BAD_METER_OFFSET if n == BAD_METER_LOT else ROW_N - 3
        set_tag(msp.add_line((cx, WATER_Y), (cx, my), dxfattribs={"layer": "W-SVC"}), id=f"SVC-{n}", lot=n)
        m = msp.add_blockref("METER", (cx, my), dxfattribs={"layer": "W-METER"})
        set_tag(m, id=f"M-{n}", lot=n)
        _text(msp, f"M-{n}", (cx + 7, my), h=2.8, layer="W-METER", align=TextEntityAlignment.MIDDLE_LEFT)

    # Notes block (planted: older text)
    note_src = ROOT / ("fixtures/old_note.txt" if old_note else "reference/standard_utility_notes.txt")
    notes = msp.add_mtext(note_src.read_text(encoding="utf-8").replace("\n", "\\P"),
                          dxfattribs={"layer": "NOTES", "char_height": 3.0, "width": 430})
    notes.set_location((1160, 250))
    set_tag(notes, id="NOTES-1")

    # Stamp area (planted: public sewer permit block missing)
    stamp_box = msp.add_lwpolyline([(1160, -60), (1590, -60), (1590, -190), (1160, -190)], close=True, dxfattribs={"layer": "TITLE"})
    set_tag(stamp_box, id="STAMP-AREA")
    _text(msp, "CITY PERMIT BLOCKS", (1375, -52), h=4, layer="TITLE")

    # Border and title block
    msp.add_lwpolyline([(-40, -330), (1620, -330), (1620, 270), (-40, 270)], close=True, dxfattribs={"layer": "TITLE"})
    msp.add_lwpolyline([(1150, -330), (1620, -330), (1620, -205), (1150, -205)], close=True, dxfattribs={"layer": "TITLE"})
    _text(msp, f"UTILITY PLAN  {SHEET_NO}", (1385, -225), h=7, layer="TITLE")
    _text(msp, "SYNTHETIC TOWNHOME SITE · RALEIGH, NC · SCALE 1\"=50'", (1385, -250), h=4, layer="TITLE")
    _text(msp, "REDLINE DEMO SHEET · NOT FOR CONSTRUCTION", (1385, -275), h=4, layer="TITLE")
    _text(msp, "N ↑", (-10, 240), h=8, layer="TITLE")
    return doc


def use_variant_b():
    """A second input: same street, different problems, so the loop is not tuned to one sheet."""
    global BAD_METER_LOT, BAD_METER_OFFSET, ESMT_HALF_WIDTH, WM_JOG, SHEET_NO
    MANHOLES["MH-3"] = (840.0, SEWER_Y)   # MH-2 -> MH-3 is 510 ft (max 400)
    BAD_METER_LOT, BAD_METER_OFFSET = 2, 9.0  # meter 9 ft inside lot 2
    ESMT_HALF_WIDTH = 12.5                # 25 ft easement (min 30)
    WM_JOG = False                        # water main stays 20 ft from the sewer: passes
    SHEET_NO = "C-4.1"


def main():
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("-o", "--out", default=str(ROOT / "sheets/plan_v0.dxf"))
    p.add_argument("--current-notes", action="store_true", help="use the current City notes (no planted note problem)")
    p.add_argument("--variant", choices=["a", "b"], default="a",
                   help="b: a second sheet with different problems (510 ft run, 25 ft easement, meter 9 ft in lot 2)")
    a = p.parse_args()
    if a.variant == "b":
        use_variant_b()
    doc = build(old_note=not a.current_notes)
    Path(a.out).parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(a.out)
    print(a.out)


if __name__ == "__main__":
    main()

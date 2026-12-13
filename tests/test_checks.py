import json
import subprocess
import sys
from collections import Counter
from pathlib import Path

import pytest

from redline.checks import esmt_width, meter_at_row, mh_spacing, notes_current, run_all
from redline.sheet import find, load, set_tag

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "sheets/plan_v0.dxf"


def test_planted_problems():
    results = run_all(load(PLAN))
    assert Counter(r["rule"] for r in results) == {
        "MH_SPACING": 4, "ESMT_WIDTH": 1, "METER_AT_ROW": 6,
        "PERMIT_BLOCK": 1, "NOTES_CURRENT": 1, "WS_SEPARATION": 1,
    }
    failures = [(r["rule"], r["entity_ids"], r["measured"]) for r in results if r["status"] == "fail"]
    assert failures == [
        ("MH_SPACING", ["MH-2", "MH-3", "SS-2"], 460),
        ("ESMT_WIDTH", ["ESMT-1", "SS-4"], 20),
        ("METER_AT_ROW", ["M-4"], 15),
        ("PERMIT_BLOCK", ["STAMP-SEWER"], 0),
        ("NOTES_CURRENT", ["NOTES-1"], 0),
        ("WS_SEPARATION", ["WM-1", "SS-2"], 6),
    ]
    for r in results:
        keys = {"rule", "status", "measured", "limit", "units", "clause", "entity_ids", "message"}
        if r["rule"] == "WS_SEPARATION":
            assert r["engineer_only"] is True
            keys.add("engineer_only")
        assert set(r) == keys


def test_fixed_copy(tmp_path):
    doc = load(PLAN)
    msp = doc.modelspace()
    mid = (560, 22)
    set_tag(msp.add_blockref("MH", mid, dxfattribs={"layer": "SS-MH"}), id="MH-6")
    first = find(doc, "SS-2")
    first.set_points([(330, 22), mid])
    second = msp.add_lwpolyline([mid, (790, 22)], dxfattribs={"layer": "SS-MAIN"})
    for seg, sid, a, b in [(first, "SS-2", "MH-2", "MH-6"), (second, "SS-5", "MH-6", "MH-3")]:
        set_tag(seg, id=sid, size_in=8, **{"from": a, "to": b})
    find(doc, "ESMT-1").set_points([(1025, 0), (1055, 0), (1055, -275), (1025, -275)])
    meter = find(doc, "M-4")
    meter.dxf.insert = (meter.dxf.insert.x, 57)
    stamp = (ROOT / "reference/public_sewer_stamp.txt").read_text()
    set_tag(msp.add_mtext(stamp, dxfattribs={"layer": "STAMPS"}), id="STAMP-SEWER")
    notes = (ROOT / "reference/standard_utility_notes.txt").read_text()
    find(doc, "NOTES-1").text = "{" + notes.replace("\n", r"\P  ") + "}"

    fixed = tmp_path / "fixed.dxf"
    doc.saveas(fixed)
    results = run_all(load(fixed))
    assert len(results) == 15
    assert [r["rule"] for r in results if r["status"] != "pass"] == ["WS_SEPARATION"]
    assert results[-1]["measured"] == pytest.approx(6)
    assert results[-1]["engineer_only"] is True

    for only, expected_code in [("MH_SPACING", 0), ("WS_SEPARATION", 1)]:
        cli = subprocess.run([sys.executable, "-m", "redline.checks", str(fixed), "--only", only],
                             capture_output=True, text=True, cwd=ROOT)
        assert cli.returncode == expected_code, cli.stderr
        assert json.loads(cli.stdout) == {"sheet": str(fixed), "results": [
            r for r in results if r["rule"] == only]}


def test_bent_main_and_narrow_easement():
    doc = load(PLAN)
    find(doc, "SS-1").set_points([(60, 22), (60, 122), (330, 122), (330, 22)])
    spacing = next(mh_spacing(doc))
    assert (spacing["status"], spacing["measured"]) == ("fail", 470)
    find(doc, "ESMT-1").set_points([(1025, 0), (1055, 0), (1048, -48),
                                    (1055, -275), (1025, -275), (1032, -48)])
    width = next(esmt_width(doc))
    assert width["measured"] == pytest.approx(16)
    assert width["status"] == "fail"


@pytest.mark.parametrize("y, status", [(-2, "pass"), (62, "pass"), (-2.01, "fail"), (62.01, "fail")])
def test_row_tolerance(y, status):
    doc = load(PLAN)
    find(doc, "M-1").dxf.insert = (185, y)
    assert next(meter_at_row(doc))["status"] == status


@pytest.mark.parametrize("changed", ["11’", "-10’", "10”"])
def test_notes_preserve_dimensions(changed):
    doc = load(PLAN)
    notes = (ROOT / "reference/standard_utility_notes.txt").read_text()
    find(doc, "NOTES-1").text = notes.replace("10’", changed)
    assert next(notes_current(doc))["status"] == "fail"

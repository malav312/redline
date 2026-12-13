import json
from math import dist

import pytest

from redline.export_3d import ROOT, export


def test_saved_pair(tmp_path):
    out = tmp_path / "scene.json"
    # The site ships the saved revised sheet even on checkouts without a runs directory.
    export(revised=ROOT / "web/data/plan_v1.dxf", out=out)
    scene = json.loads(out.read_text())
    assert scene["depths"] == "schematic" and scene["units"] == "ft"
    before, after = [scene["versions"][v]["entities"] for v in ("before", "after")]
    for added in ("MH-2A", "SS-2a", "SS-2b", "STAMP-SEWER"):
        assert added not in before and added in after
    assert "SS-2" in before and "SS-2" not in after
    assert after["SS-2a"]["size_in"] == 8
    assert before["M-4"]["points"] != after["M-4"]["points"]
    assert {e["layer"] for e in after.values()} >= {
        "ROW", "LOTS", "SS-MAIN", "SS-MH", "W-MAIN", "W-SVC", "W-METER", "SS-ESMT", "EX-STORM"}
    review = json.loads((ROOT / "web/data/review.json").read_text())
    for item, original in zip(scene["items"], review["items"], strict=True):
        for key in ("rule", "delta", "status", "changed_ids"):
            assert item[key] == original[key]
        for v in ("before", "after"):
            assert item[v]["entity_ids"] == original[v]["entity_ids"]
            if item["rule"] == "WS_SEPARATION":
                d = item[v]["dimension"]
                assert dist(*d["points"]) == pytest.approx(item[v]["measured"])
                assert set(d["entity_ids"]) <= scene["versions"][v]["entities"].keys()


def test_requires_revised_dxf(tmp_path):
    out = tmp_path / "scene.json"
    with pytest.raises(FileNotFoundError, match="Revised DXF is missing"):
        export(revised=tmp_path / "plan_v1.dxf", out=out)
    assert not out.exists()

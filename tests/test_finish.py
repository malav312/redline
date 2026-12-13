import json
from pathlib import Path

import yaml

from redline.clouds import bbox_of
from redline.finish import finish
from redline.sheet import by_layer, find, load

ROOT = Path(__file__).resolve().parents[1]


def example_inputs(folder):
    base = ROOT / "sheets/plan_v0.dxf"
    fixed = folder / "fixed.dxf"
    doc = load(base)
    easement = find(doc, "ESMT-1")
    easement.set_points([(1025, 0), (1055, 0), (1055, -275), (1025, -275)])
    label = next(e for e in by_layer(doc, "SS-ESMT") if e.dxftype() == "TEXT")
    label.dxf.text = "30' SS ESMT"
    doc.saveas(fixed)
    rules = yaml.safe_load((ROOT / "redline/rules.yaml").read_text())["rules"]
    change = {"rule": "ESMT_WIDTH", "delta": 1, "changed_ids": ["ESMT-1"],
              "clause": next(r["clause"] for r in rules if r["id"] == "ESMT_WIDTH"),
              "summary": "Widened the easement by 5 ft on each side of SS-4 and updated its width label.",
              "before": 20, "after": 30}
    changes = folder / "changes.json"
    changes.write_text(json.dumps([change]))
    return base, fixed, changes


def test_finish(tmp_path):
    base, fixed, changes = example_inputs(tmp_path)
    out = tmp_path / "sheets/plan_v1.dxf"
    data = tmp_path / "web/data"
    finish(base, fixed, changes, out, data)
    result = load(out)
    cloud, marker, label = list(by_layer(result, "REVISIONS"))
    assert cloud.dxftype() == "LWPOLYLINE" and cloud.closed and cloud.dxf.color == 1
    assert all(bulge > 0 for (bulge,) in cloud.get_points("b"))
    assert marker.closed and len(marker) == 3 and label.dxf.text == "1"
    assert bbox_of(result, ["ESMT-1"]) == (1025, -275, 1055, 0)
    summary = json.loads((data / "summary.json").read_text())
    assert summary["counts"] == {"total": 1, "fixed": 1, "needs_engineer": 0}
    item, = summary["items"]
    letter = (tmp_path / "response_letter.md").read_text()
    for value in ("1. **Sanitary sewer easement width", "20 ft → 30 ft",
                  item["summary"], item["clause"], item["comment"], "licensed engineer"):
        assert value in letter
    assert item["case"] == "SPR-0074-2022"
    for name in ("before.png", "after.png", "response_letter.md"):
        assert (data / name).read_bytes() == (tmp_path / name).read_bytes()
    assert (data / "before.png").read_bytes() != (data / "after.png").read_bytes()
    assert (data / "plan_v1.dxf").read_bytes() == out.read_bytes()

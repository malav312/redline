import json
from xml.etree import ElementTree

from redline.export_web import export
from redline.make_sheet import build
from redline.sheet import find


def test_export_saved_review(tmp_path):
    out = tmp_path / "web"
    out.mkdir()
    base = tmp_path / "original.dxf"
    doc = build()
    meter = find(doc, "M-4")
    label = doc.modelspace().add_text("OLD", dxfattribs={"layer": "ANNO", "insert": meter.dxf.insert})
    distant = doc.modelspace().add_text("OLD", dxfattribs={"layer": "ANNO", "insert": (900, 75)})
    doc.saveas(base)
    meter.translate(0, -16, 0)
    label.dxf.text = "NEW"
    distant.dxf.text = "UNRELATED"
    doc.saveas(tmp_path / "plan_v1.dxf")
    (tmp_path / "response_letter.md").write_text("Fixture letter")
    changes, tasks = [], []
    for i, (rule, status, ids) in enumerate([
        ("METER_AT_ROW", "fixed", ["M-4"]), ("WS_SEPARATION", "needs engineer", ["WM-1", "SS-2"])
    ], start=1):
        folder = tmp_path / str(i)
        folder.mkdir()
        check = {"entity_ids": ids, "units": "ft", "measured": 15}
        changes.append(dict(task_id=str(i), rule=rule, status=status, delta=i, before=check,
                            after=check, changed_ids=ids if i == 1 else []))
        tasks.append(dict(task_id=str(i), title=rule, comment="Fixture comment"))
        droid = dict(rule=rule, needs_engineer="Which alignment?")
        if i == 1:
            droid = dict(rule=rule, script="def apply(doc): pass", summary="Moved meter")
            (folder / "verdict.json").write_text(json.dumps(dict(accepted=True, regressions=[])))
        raw = {"result": json.dumps(droid), "duration_ms": 100 * i, "num_turns": 1,
               "session_id": f"session-{i}", "usage": {"input_tokens": 10, "cache_read_input_tokens": 20,
               "cache_creation_input_tokens": 3, "thinking_tokens": 7, "output_tokens": 12,
               "by_model": {"fixture-model": {}}}}
        (folder / "droid.json").write_text(json.dumps(raw))
    (tmp_path / "changes.json").write_text(json.dumps(changes))
    (tmp_path / "tasks.json").write_text(json.dumps(tasks))
    (out / "summary.json").write_text(json.dumps({"items": tasks}))
    export(base, tmp_path, out)
    review = json.loads((out / "review.json").read_text())
    assert review["counts"] == {"fixed": 1, "needs_engineer": 1}
    for item in review["items"]:
        l, t, r, b = item["box"]
        assert 0 <= l < r <= 1 and 0 <= t < b <= 1
    fixed, pending = review["items"]
    assert review["run"] == {"droids": 2, "total_duration_ms": 300, "longest_ms": 200,
                             "output_tokens": 24, "gateway": None, "board_channel": None}
    assert fixed["droid"] == {"model": "fixture-model", "input_tokens": 33, "thinking_tokens": 7,
                              "output_tokens": 12, "session_id": "session-1", "duration_ms": 100,
                              "num_turns": 1}
    assert fixed["board"] == {"task_id": "1", "channel": None, "state": None, "agent": "redline-fixer"}
    assert fixed["sandbox"] == {"accepted": True, "regressions": 0, "rules_checked": 6,
                                "runner": "Vercel Sandbox"}
    assert [(line["op"], line["id"], line["layer"], line["text"]) for line in fixed["diff"]] == [
        ("-", "M-4", "W-METER", "meter M-4 (lot 4) at (395.0, 75.0), 15.0 ft outside the ROW"),
        ("-", "", "ANNO", 'label "OLD"'),
        ("+", "M-4", "W-METER", "meter M-4 (lot 4) at (395.0, 59.0), 0.0 ft outside the ROW"),
        ("+", "", "ANNO", 'label "NEW"'),
    ]
    assert pending["diff"] == [] and pending["sandbox"] is None
    assert fixed["verdict"] == {"accepted": True, "regressions": 0}
    assert fixed["script"] == "def apply(doc): pass"
    assert pending["needs_engineer"] == "Which alignment?" and pending["verdict"] is None
    images = [(out / name).read_bytes() for name in ("before.svg", "after.svg")]
    assert images[0] != images[1]
    before, after = map(ElementTree.fromstring, images)
    for key in ("width", "height", "viewBox"):
        assert before.attrib[key] == after.attrib[key]

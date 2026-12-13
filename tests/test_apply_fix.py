import json
from pathlib import Path
import subprocess
import sys

from redline.sheet import find, load

ROOT = Path(__file__).resolve().parents[1]
PLAN = ROOT / "sheets/plan_v0.dxf"

SPLIT_PIPE = """
from redline.sheet import find, set_tag

def apply(doc):
    msp = doc.modelspace()
    middle = (560, 22)
    set_tag(msp.add_blockref("MH", middle, dxfattribs={"layer": "SS-MH"}), id="MH-2A")
    pipe = find(doc, "SS-2")
    start, end = pipe.get_points("xy")
    msp.delete_entity(pipe)
    for suffix, points, a, b in [
        ("a", [start, middle], "MH-2", "MH-2A"),
        ("b", [middle, end], "MH-2A", "MH-3"),
    ]:
        segment = msp.add_lwpolyline(points, dxfattribs={"layer": "SS-MAIN", "const_width": 1.2})
        set_tag(segment, id="SS-2" + suffix, size_in=8, **{"from": a, "to": b})
    return ["MH-2A", "SS-2a", "SS-2b"]
"""


def droid(tmp_path, script):
    path = tmp_path / "droid.json"
    path.write_text(json.dumps(dict(rule="MH_SPACING", summary="Split SS-2.", script=script)))
    return path


def test_local_runner_accepts_split_pipe(tmp_path, monkeypatch):
    script = droid(tmp_path, SPLIT_PIPE)
    if sys.platform == "darwin":
        monkeypatch.setenv("ESBUILD_BINARY_PATH", str(ROOT / "node_modules/esbuild/bin/esbuild"))
    command = ["node", "--import", str(ROOT / "node_modules/tsx/dist/loader.mjs"),
               str(ROOT / "redline/run_task.ts"), "--sheet", str(PLAN), "--droid", str(script),
               "--task", "spacing"]
    preview = json.loads(subprocess.check_output([*command, "--dry-run"], cwd=tmp_path))
    assert preview["mode"] == "sandbox"
    assert not (tmp_path / "runs").exists()
    verdict = json.loads(subprocess.check_output([*command, "--local"], cwd=tmp_path))
    run = tmp_path / "runs/plan_v0/spacing"
    assert verdict == json.loads((run / "verdict.json").read_text())
    assert verdict["accepted"] and verdict["fixed"] and not verdict["regressions"]
    assert {r["measured"] for r in verdict["target_before"] if r["status"] == "fail"} == {460}
    halves = [r for r in verdict["target_after"] if "MH-2A" in r["entity_ids"]]
    assert len(halves) == 2 and all(r["measured"] == 230 and r["status"] == "pass" for r in halves)
    assert set(verdict["changed_ids"]) == {"MH-2A", "SS-2a", "SS-2b"}
    assert find(load(str(run / "fixed.dxf")), "MH-2A") is not None


def test_rejects_meter_regression(tmp_path):
    script = SPLIT_PIPE.replace('    return ["MH-2A"', '''    find(doc, "M-1").dxf.insert = (185, 75)
    return ["M-1", "MH-2A"''')
    output = tmp_path / "fixed.dxf"
    verdict = json.loads(subprocess.check_output(
        [sys.executable, "-m", "redline.apply_fix", PLAN, droid(tmp_path, script), output], cwd=ROOT
    ))
    assert verdict["fixed"] and not verdict["accepted"]
    regression, = verdict["regressions"]
    assert (regression["rule"], regression["entity_ids"]) == ("METER_AT_ROW", ["M-1"])


def test_engineer_response_needs_no_sheet(tmp_path):
    response = tmp_path / "engineer.json"
    response.write_text(json.dumps({"rule": "WS_SEPARATION", "needs_engineer": "Move the water main?"}))
    output = tmp_path / "fixed.dxf"
    verdict = json.loads(subprocess.check_output(
        [sys.executable, "-m", "redline.apply_fix", tmp_path / "missing.dxf", response, output], cwd=ROOT
    ))
    assert verdict == {"accepted": False, "needs_engineer": "Move the water main?"}
    assert not output.exists()


def test_unwrap_droid_exec_output():
    from redline.apply_fix import unwrap
    inner = {"rule": "MH_SPACING", "script": "def apply(doc):\n    return []\n", "summary": "x"}
    wrapped = {"type": "result", "is_error": False,
               "result": "```json\n" + json.dumps(inner) + "\n```"}
    assert unwrap(wrapped) == inner
    assert unwrap(inner) == inner
    assert unwrap({"result": json.dumps({"rule": "WS_SEPARATION", "needs_engineer": "?"})})["needs_engineer"] == "?"

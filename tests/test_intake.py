import itertools
import json
import sys
from pathlib import Path

import pytest
import yaml

from redline import board, intake, prompt


@pytest.fixture
def checks_json():
    def failed(rule, measured, limit, units, *ids):
        return dict(rule=rule, status="fail", measured=measured, limit=limit, units=units,
                    clause="sample clause", entity_ids=list(ids), message=f"Failed {rule}.")

    results = [
        failed("MH_SPACING", 460, 400, "ft", "SS-2", "MH-2", "MH-3"),
        failed("ESMT_WIDTH", 20, 30, "ft", "ESMT-1"),
        failed("METER_AT_ROW", 15, 2, "ft", "M-4"),
        failed("PERMIT_BLOCK", False, True, "", "STAMP-SEWER"),
        failed("NOTES_CURRENT", "old", "current", "", "NOTES-1"),
        failed("WS_SEPARATION", 6, 10, "ft", "WM-1", "SS-2"),
    ]
    passed = dict(results[0], status="pass", entity_ids=["SS-1"])
    return json.dumps({"sheet": "sheets/plan_v0.dxf", "results": [passed, *results]})


def test_intake_and_prompts(tmp_path, monkeypatch, capsys, checks_json):
    monkeypatch.chdir(tmp_path)
    monkeypatch.setattr(board, "_dry_ids", itertools.count(1))

    def fixture_subprocess(command, **kwargs):
        assert command == [sys.executable, "-m", "redline.checks", "sheets/plan_v0.dxf"]
        return intake.subprocess.CompletedProcess(command, 1, stdout=checks_json)

    monkeypatch.setattr(intake.subprocess, "run", fixture_subprocess)
    intake.main(["sheets/plan_v0.dxf", "--dry-run", "--channel", "demo"])
    output = capsys.readouterr().out
    assert output.count("board tasks create") == output.count("board reply") == 6
    assert "demo" in output
    for item in ["Measured: 460 ft", "Limit: 400 ft", "sample clause", "SS-2, MH-2, MH-3", "engineer only"]:
        assert item in output
    path = Path("runs/plan_v0/tasks.json")
    tasks = json.loads(path.read_text())
    assert [t["result"] for t in tasks] == json.loads(checks_json)["results"][1:]
    assert [t["task_id"] for t in tasks] == [f"dry-{i}" for i in range(1, 7)]
    assert tasks[0]["title"] == tasks[0]["result"]["message"]
    for task in tasks[1:5]:
        assert task["title"] == task["past_comments"][0]
        assert len(task["title"]) < 200

    for task in tasks:
        prompt.main([str(path), task["task_id"]])
        content = (path.parent / task["task_id"] / "prompt.md").read_text()
        assert json.dumps(task["result"], ensure_ascii=False, indent=2) in content
        assert json.dumps(task["past_comments"], ensure_ascii=False, indent=2) in content
        rule = prompt.rule_entries()[task["rule"]]
        assert yaml.safe_dump(rule, allow_unicode=True, sort_keys=False) in content
        sources = ["SHEET_SPEC.md", "redline/sheet.py", ".factory/droids/redline-fixer.md"]
        if "reference" in rule:
            sources.append(rule["reference"])
        for name in sources:
            assert (prompt.ROOT / name).read_text() in content


def test_shortest_relevant_comment(tmp_path):
    path = tmp_path / "comments.csv"
    path.write_text("requirement,comment\n"
                    "Manhole spacing,Check fire hydrant spacing.\n"
                    "Manhole spacing,Please check the spacing between these manholes.\n"
                    "Manhole spacing,Check manhole spacing.\n"
                    "Meter location,Check manholes.\n")
    assert intake.past_comments(path)["MH_SPACING"] == [
        "Check manhole spacing.", "Please check the spacing between these manholes."
    ]


def test_board_lifecycle_dry_run(capsys, monkeypatch):
    def unexpected(*args, **kwargs):
        pytest.fail("dry run invoked a subprocess")

    monkeypatch.setattr(board.subprocess, "run", unexpected)
    task_id = board.create_task("demo", "Test task", dry_run=True)
    board.claim(task_id, dry_run=True)
    board.reply(task_id, "Details", dry_run=True)
    board.complete(task_id, "Fixed", dry_run=True)
    board.release(task_id, dry_run=True)
    lines = capsys.readouterr().out.splitlines()
    assert len(lines) == 5
    assert lines[1:] == [
        f"vercel board tasks claim --as redline-fixer {task_id}", f"vercel board reply --as redline-fixer -- {task_id} Details",
        f"vercel board tasks complete --as redline-fixer -- {task_id} Fixed", f"vercel board tasks release --as redline-fixer {task_id}",
    ]


@pytest.mark.parametrize(("raw", "expected"), [
    ('{"id":812}', "812"), ('{"task":{"id":"abc-123"}}', "abc-123"),
    ("Created task #812", "812"), ("812\n", "812"),
])
def test_task_id(raw, expected):
    assert board._task_id(raw) == expected


def test_unrecognized_id_is_logged(caplog):
    with pytest.raises(ValueError):
        board._task_id("Warning: 400 ft")
    assert "Warning: 400 ft" in caplog.text

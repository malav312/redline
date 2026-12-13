"""Run every redline task on the Board through the whole loop, in one command.

    python -m redline.run_all runs/plan_v0/tasks.json --sheet sheets/plan_v0.dxf [--local]

For each task: claim it on the Board, have a Droid write the fix (all Droids run in
parallel), then apply the fixes one after another to a single working sheet, each checked
by the runner (Vercel Sandbox, or --local). The verdict goes back to the task's thread: an
accepted fix completes the task, anything else is released to a person. Ends by writing
the redlined sheet, revision clouds and response letter with redline.finish.

--reuse keeps a Droid answer already on disk (no model call); --dry-run prints the Board
commands instead of sending them and implies --reuse; --only RULE limits the run.
"""
from __future__ import annotations

import argparse
import json
import shutil
import subprocess
import sys
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

from redline import board
from redline.apply_fix import unwrap
from redline.prompt import build_prompt

ROOT = Path(__file__).resolve().parents[1]


def log(msg):
    print(msg, file=sys.stderr, flush=True)


def safe(step, fn, *a, **kw):
    """Board calls must not stop the run (e.g. a task already claimed or completed)."""
    try:
        return fn(*a, **kw)
    except subprocess.CalledProcessError as e:
        log(f"  board {step} failed (exit {e.returncode}); continuing")
    except subprocess.TimeoutExpired:
        log(f"  board {step} did not return in time (it may still have worked); continuing")


def run_droid(task, folder, model, reuse):
    prompt, out = folder / "prompt.md", folder / "droid.json"
    prompt.write_text(build_prompt(task), encoding="utf-8")
    if reuse and out.exists():
        return unwrap(json.loads(out.read_text()))
    proc = subprocess.run(["droid", "exec", "-f", str(prompt), "-o", "json", "-m", model, "--append-system-prompt",
                           "Answer only from the material in the prompt: do not run commands, read other files or edit anything."],
                          cwd=ROOT, text=True, capture_output=True, timeout=900)
    out.write_text(proc.stdout)
    if proc.returncode:
        raise RuntimeError(f"droid exec exit {proc.returncode}: {proc.stderr.strip()[-300:]}")
    return unwrap(json.loads(proc.stdout))


def run_fix(task_id, sheet, folder, local):
    cmd = ["npm", "run", "-s", "task", "--", "--task", task_id, "--sheet", str(sheet),
           "--droid", str(folder / "droid.json")] + (["--local"] if local else [])
    subprocess.run(cmd, cwd=ROOT, check=True, stdout=sys.stderr)
    return json.loads((folder / "verdict.json").read_text())


def fmt(r):
    m = r.get("measured")
    return f"{m:g} {r.get('units', '')}".strip() if isinstance(m, (int, float)) else str(m)


def after_of(task, verdict):
    """The after-result that stands for this fix (worst of the new pieces for a split)."""
    after = verdict.get("target_after", [])
    changed, before_ids = set(verdict.get("changed_ids", [])), set(task["result"]["entity_ids"])
    rel = [r for r in after if changed & set(r["entity_ids"])] \
        or [r for r in after if before_ids <= set(r["entity_ids"])] or after
    nums = [r for r in rel if isinstance(r.get("measured"), (int, float))]
    if len(nums) > 1:
        limit = task["result"].get("limit")
        low_is_bad = isinstance(limit, (int, float)) and task["rule"] in {"ESMT_WIDTH", "WS_SEPARATION"}
        return (min if low_is_bad else max)(nums, key=lambda r: r["measured"])
    return rel[0] if rel else task["result"]


def reply_text(task, droid, verdict):
    before = task["result"]
    if "needs_engineer" in droid:
        return f"Needs the engineer: {droid['needs_engineer']} ({before['clause']})"
    if verdict["accepted"]:
        after = after_of(task, verdict)
        return (f"Fixed by Droid, checked by the runner: {fmt(before)} → {fmt(after)} "
                f"(limit {before.get('limit')}, {before['clause']}). Changed {', '.join(verdict['changed_ids'])}. "
                f"No other check got worse. {droid.get('summary', '')}").strip()
    why = f"{len(verdict['regressions'])} other check(s) broke" if verdict.get("regressions") else "the check still fails"
    return f"Droid fix rejected: {why}. Releasing to a person."


def main(argv=None):
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    p.add_argument("manifest", type=Path)
    p.add_argument("--sheet", type=Path, required=True)
    p.add_argument("--model", default="claude-opus-5-5")
    p.add_argument("--local", action="store_true", help="check fixes on this machine, not Vercel Sandbox")
    p.add_argument("--reuse", action="store_true")
    p.add_argument("--dry-run", action="store_true")
    p.add_argument("--only", action="append", help="rule id(s) to run")
    p.add_argument("--no-finish", action="store_true")
    p.add_argument("--web-data", type=Path, help="where finish writes the page data (default web/data)")
    a = p.parse_args(argv)
    reuse = a.reuse or a.dry_run

    tasks = [t for t in json.loads(a.manifest.read_text()) if not a.only or t["rule"] in a.only]
    run_dir = ROOT / "runs" / a.sheet.stem  # where the runner (run_task.ts) writes each verdict
    # The working sheet keeps the original's name so every task's output lands in run_dir.
    work = run_dir / "_work" / a.sheet.name
    work.parent.mkdir(parents=True, exist_ok=True)
    shutil.copyfile(a.sheet, work)

    done = set() if a.dry_run else {t["task_id"] for t in tasks if board.state(t["task_id"]) == "completed"}
    if done:
        log(f"{len(done)} task(s) already completed on the Board: re-applying their saved fixes without posting")
    log(f"claiming {len(tasks) - len(done)} task(s)")
    for t in tasks:
        (run_dir / t["task_id"]).mkdir(parents=True, exist_ok=True)
        if t["task_id"] not in done:
            safe("claim", board.claim, t["task_id"], dry_run=a.dry_run)

    log(f"asking {len(tasks)} Droid(s) in parallel ({'reusing saved answers' if reuse else a.model})")
    with ThreadPoolExecutor(max_workers=6) as pool:
        futures = {t["task_id"]: pool.submit(run_droid, t, run_dir / t["task_id"], a.model,
                                             reuse or t["task_id"] in done) for t in tasks}
    answers = {}
    for t in tasks:
        try:
            answers[t["task_id"]] = futures[t["task_id"]].result()
        except Exception as e:  # one bad Droid must not stop the rest
            log(f"  {t['rule']}: droid failed: {e}")

    changes = []
    for t in tasks:
        tid, folder = t["task_id"], run_dir / t["task_id"]
        droid = answers.get(tid)
        if droid is None:
            safe("reply", board.reply, tid, "Droid did not return a fix. Releasing to a person.", dry_run=a.dry_run)
            safe("release", board.release, tid, dry_run=a.dry_run)
            continue
        verdict = {"accepted": False, "changed_ids": []} if "needs_engineer" in droid \
            else run_fix(tid, work, folder, a.local)
        text = reply_text(t, droid, verdict)
        log(f"  {t['rule']}: {text}")
        post = tid not in done
        if post:
            safe("reply", board.reply, tid, text, dry_run=a.dry_run)
        if verdict["accepted"]:
            shutil.copyfile(folder / "fixed.dxf", work)  # the next fix builds on this one
            if post:
                safe("complete", board.complete, tid, "Fixed and verified", dry_run=a.dry_run)
            status, after = "fixed", after_of(t, verdict)
        else:
            if post:
                safe("release", board.release, tid, dry_run=a.dry_run)
            status, after = "needs engineer", t["result"]
        changes.append(dict(rule=t["rule"], delta=len(changes) + 1, status=status,
                            changed_ids=verdict.get("changed_ids", []), before=t["result"], after=after,
                            units=t["result"].get("units", ""), clause=t["result"]["clause"],
                            summary=droid.get("summary") or droid.get("needs_engineer") or text,
                            task_id=tid))

    (run_dir / "changes.json").write_text(json.dumps(changes, ensure_ascii=False, indent=2) + "\n")
    fixed = sum(c["status"] == "fixed" for c in changes)
    log(f"{fixed} fixed, {len(changes) - fixed} for the engineer, {len(tasks) - len(changes)} without a Droid answer")
    if not a.no_finish and changes:
        from redline.finish import finish
        out = run_dir / f"{a.sheet.stem.replace('_v0', '')}_v1.dxf"
        finish(a.sheet, work, run_dir / "changes.json", out, web_data=a.web_data)
        log(f"wrote {out}, response_letter.md and web/data/")
    print(json.dumps({"fixed": fixed, "needs_engineer": len(changes) - fixed, "changes": str(run_dir / "changes.json")}))


if __name__ == "__main__":
    main()

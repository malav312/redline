"""Apply one droid response and print its before/after check verdict."""

import argparse
import json
import subprocess
import sys
from contextlib import redirect_stdout
from pathlib import Path

from redline.sheet import load


def check(sheet):
    proc = subprocess.run(
        [sys.executable, "-m", "redline.checks", str(sheet)], stdout=subprocess.PIPE, text=True
    )
    if proc.returncode not in (0, 1) or not proc.stdout.strip():
        proc.check_returncode()
    return json.loads(proc.stdout)["results"]


def instance(result):
    rule, ids = result["rule"], result["entity_ids"]
    if rule in {"PERMIT_BLOCK", "NOTES_CURRENT"}:
        return rule, None
    return rule, ids[-1] if rule == "MH_SPACING" else ids[0]


def unwrap(raw):
    """Return the redline-fixer JSON, whether given bare or inside `droid exec -o json` output.

    `droid exec -o json` prints {"type": "result", "result": "<the model's text>", ...};
    the model's text is the fixer JSON, sometimes inside a ```json fence.
    """
    if "script" in raw or "needs_engineer" in raw:
        return raw
    if raw.get("is_error") in (True, "True", "true"):
        raise ValueError(f"droid run failed: {str(raw.get('result'))[:300]}")
    text = str(raw.get("result", "")).strip()
    if text.startswith("```"):
        text = text.split("\n", 1)[1] if "\n" in text else ""
        text = text.rsplit("```", 1)[0]
    start, end = text.find("{"), text.rfind("}")
    if start < 0 or end < start:
        raise ValueError("droid output has no JSON object in its result")
    inner = json.loads(text[start:end + 1])
    if "script" not in inner and "needs_engineer" not in inner:
        raise ValueError("droid JSON has neither 'script' nor 'needs_engineer'")
    return inner


def apply_fix(source, response, output):
    droid = unwrap(json.loads(response.read_text()))
    if "needs_engineer" in droid:
        return {"accepted": False, "needs_engineer": droid["needs_engineer"]}
    if source.resolve() == output.resolve():
        raise ValueError("Input and output DXFs must have different paths")

    doc = load(str(source))
    namespace = {}
    with redirect_stdout(sys.stderr):
        exec(compile(droid["script"], str(response), "exec"), namespace)
        changed = namespace["apply"](doc)
    if not isinstance(changed, list) or not all(isinstance(i, str) for i in changed):
        raise ValueError("apply(doc) must return a list of entity IDs")
    doc.saveas(output)

    before, after = check(source), check(output)
    rule = droid["rule"]
    target_before = [r for r in before if r["rule"] == rule]
    target_after = [r for r in after if r["rule"] == rule]
    passed = {instance(r) for r in before if r["status"] == "pass"}
    regressions = [r for r in after if r["status"] == "fail" and instance(r) in passed]

    # Splitting a failing pipe replaces one check instance with two new ones.
    old_failures = {instance(r) for r in target_before if r["status"] == "fail"}
    new_passes = {instance(r) for r in target_after if r["status"] == "pass"} - passed
    new_failures = sum(r["status"] == "fail" for r in target_after)
    fixed = bool(old_failures & new_passes) or (new_failures < len(old_failures) and bool(new_passes))
    return dict(rule=rule, target_before=target_before, target_after=target_after,
                fixed=fixed, regressions=regressions, changed_ids=changed,
                accepted=fixed and not regressions)


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    for name in ("source", "response", "output"):
        parser.add_argument(name, type=Path)
    args = parser.parse_args()
    print(json.dumps(apply_fix(args.source, args.response, args.output)))


if __name__ == "__main__":
    main()

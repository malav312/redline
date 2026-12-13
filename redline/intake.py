"""Turn failed checks on a DXF sheet into Board tasks and a local manifest."""
import argparse
import csv
import json
from pathlib import Path
import re
import subprocess
import sys

from redline import board
from redline.prompt import ROOT, rule_entries

# Each pair matches the mapped requirement, then the actual comment.
MATCHES = {
    "MH_SPACING": (r"manhole spacing", r"manhole|\b(?:ss)?mh\b"),
    "ESMT_WIDTH": (r"sewer easement|easement callouts", r"(?=.*(?:easement|corsse))(?=.*(?:width|wide|30\s*(?:ft|')))"),
    "METER_AT_ROW": (r"meter location", r"(?=.*(?:meter|\bwm\b))(?=.*(?:\brow\b|r/w|right.of.way))"),
    "PERMIT_BLOCK": (r"(?:permit|signature) blocks?", r"^(?!.*(?:remove|private))(?=.*(?:add|include|provide|missing)).*(?:permit|signature) blocks?"),
    "NOTES_CURRENT": (r"standard (?:utility )?notes", r"(?:standard|std\.?) (?:utility )?notes"),
    "WS_SEPARATION": (r"separation", r"(?=.*water)(?=.*sewer)(?=.*(?:horizontal|lateral))(?=.*separat)"),
}


def past_comments(path):
    found = {rule: set() for rule in MATCHES}
    with path.open(encoding="utf-8-sig", newline="") as source:
        for row in csv.DictReader(source):
            comment = row["comment"].strip()
            for rule, (requirement, wording) in MATCHES.items():
                if re.search(requirement, row["requirement"], re.I) and re.search(wording, comment, re.I | re.S):
                    found[rule].add(comment)
    return {rule: sorted(values, key=lambda c: (len(c), c))[:2] for rule, values in found.items()}


def run_checks(dxf):
    proc = subprocess.run(
        [sys.executable, "-m", "redline.checks", str(dxf)],
        stdout=subprocess.PIPE, text=True,
    )
    if proc.returncode == 1 and proc.stdout.strip():
        report = json.loads(proc.stdout)
        if any(result["status"] == "fail" for result in report["results"]):
            return report
    proc.check_returncode()
    return json.loads(proc.stdout)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dxf", type=Path)
    parser.add_argument("--channel", default="redline")
    parser.add_argument("--dry-run", action="store_true")
    args = parser.parse_args(argv)
    report = run_checks(args.dxf)
    comments = past_comments(ROOT / "data/pu_corrections_mapped.csv")
    rules = rule_entries()
    path = Path("runs") / args.dxf.stem / "tasks.json"
    path.parent.mkdir(parents=True, exist_ok=True)
    tasks = []
    for result in report["results"]:
        if result["status"] != "fail":
            continue
        rule = result["rule"]
        examples = comments.get(rule, [])
        title = examples[0] if examples and len(examples[0]) < 200 else result["message"]
        units = result.get("units", "")
        details = (
            f"Measured: {result['measured']} {units}\nLimit: {result['limit']} {units}\n"
            f"Clause: {result['clause']}\nEntity ids: {', '.join(result['entity_ids'])}"
        )
        if result.get("engineer_only") or rules[rule].get("engineer_only"):
            details += "\nengineer only"
        task_id = board.create_task(args.channel, title, dry_run=args.dry_run)
        tasks.append(dict(task_id=task_id, rule=rule, result=result, title=title, past_comments=examples))
        path.write_text(json.dumps(tasks, ensure_ascii=False, indent=2) + "\n")
        board.reply(task_id, details, dry_run=args.dry_run)
    if not tasks:
        path.write_text("[]\n")
    print(path)


if __name__ == "__main__":
    main()

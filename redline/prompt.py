"""Build a self-contained redline-fixer prompt for one Board task."""
import argparse
import json
from pathlib import Path

import yaml

ROOT = Path(__file__).resolve().parents[1]


def rule_entries():
    rules = yaml.safe_load((ROOT / "redline/rules.yaml").read_text())["rules"]
    return {rule["id"]: rule for rule in rules}


def build_prompt(task):
    rule = rule_entries()[task["rule"]]
    sections = [
        (".factory/droids/redline-fixer.md", (ROOT / ".factory/droids/redline-fixer.md").read_text()),
        ("Failed check", json.dumps(task["result"], ensure_ascii=False, indent=2)),
        ("redline/rules.yaml", yaml.safe_dump(rule, allow_unicode=True, sort_keys=False)),
        ("Past City comments (historical examples)", json.dumps(task["past_comments"], ensure_ascii=False, indent=2)),
    ]
    for name in ["SHEET_SPEC.md", "redline/sheet.py"]:
        sections.append((name, (ROOT / name).read_text()))
    if "reference" in rule:
        name = rule["reference"]
        sections.append((name, (ROOT / name).read_bytes().decode("utf-8")))
    return "\n\n".join(f"## {heading}\n\n{body}" for heading, body in sections)


def main(argv=None):
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("manifest", type=Path)
    parser.add_argument("task_id")
    args = parser.parse_args(argv)
    if args.task_id in (".", "..") or Path(args.task_id).name != args.task_id:
        parser.error("expected a task id")
    tasks = json.loads(args.manifest.read_text())
    task = next((t for t in tasks if t["task_id"] == args.task_id), None)
    if task is None:
        parser.error(f"task {args.task_id!r} absent from {args.manifest}")
    prompt = build_prompt(task)
    path = args.manifest.parent / args.task_id / "prompt.md"
    path.parent.mkdir(parents=True, exist_ok=True)
    path.write_text(prompt, encoding="utf-8")
    print(path)


if __name__ == "__main__":
    main()

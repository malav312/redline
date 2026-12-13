"""Package a redlined DXF, rendered comparison and review response."""
import argparse
import csv
import json
from pathlib import Path
from shutil import copyfile

import yaml

from redline.clouds import bbox_of, revision_cloud
from redline.render import render
from redline.sheet import load

ROOT = Path(__file__).resolve().parents[1]

# Identify exact review records within the mapped City comment archive.
COMMENTS = {
    "MH_SPACING": ("SPR-0045-2025", "Maximum distance between manholes"),
    "ESMT_WIDTH": ("SPR-0074-2022", "The standard width"),
    "METER_AT_ROW": ("SPR-0005-2022", "Water meters should be in the right of way"),
    "PERMIT_BLOCK": ("SPR-0084-2024", "Please add the public sewer permit block"),
    "NOTES_CURRENT": ("SPR-0013-2025", "Add updated standard utility notes."),
    "WS_SEPARATION": ("SPR-0002-2022", "Ensure the water and sewer lines"),
}


def measurement(value, units):
    if isinstance(value, dict) and "measured" in value:
        return measurement(value["measured"], value.get("units", units))
    if isinstance(value, (int, float)) and not isinstance(value, bool):
        return f"{value:g} {units}".strip()
    if isinstance(value, str):
        return value
    return json.dumps(value, ensure_ascii=False)


def finish(base, fixed, changes, out, web_data=None):
    base, fixed, changes, out = map(Path, (base, fixed, changes, out))
    web_data = Path(web_data or ROOT / "web/data")
    run = changes.parent
    rules = {r["id"]: r for r in yaml.safe_load((ROOT / "redline/rules.yaml").read_text())["rules"]}
    with (ROOT / "data/pu_corrections_mapped.csv").open(encoding="utf-8", newline="") as f:
        records = list(csv.DictReader(f))
    original, doc = load(base), load(fixed)
    items = []
    letter = [f"# Plan review response — {base.stem}", ""]
    for change in json.loads(changes.read_text()):
        rule = change["rule"]
        spec = rules[rule]
        case, prefix = COMMENTS[rule]
        record = next(r for r in records if r["case"] == case and r["comment"].startswith(prefix))
        ids = change["changed_ids"]
        status = change.get("status", "fixed").lower().replace("_", " ").replace("-", " ")
        needs_review = spec.get("engineer_only") or status != "fixed" or not ids
        if ids:
            bounds = [b for sheet in (original, doc) if (b := bbox_of(sheet, ids))]
            if not bounds:
                raise ValueError(f"Delta {change['delta']} has no matching geometry for {ids}")
            left, bottom, right, top = zip(*bounds)
            envelope = (min(left), min(bottom), max(right), max(top))
            revision_cloud(doc.modelspace(), envelope, change["delta"])
        units = change.get("units", "ft" if rule in {"MH_SPACING", "ESMT_WIDTH", "METER_AT_ROW", "WS_SEPARATION"} else "")
        item = dict(change, title=spec["title"], comment=change.get("comment") or record["comment"],
                    status="needs engineer" if needs_review else "fixed",
                    before=measurement(change["before"], units), after=measurement(change["after"], units),
                    before_image="data/before.png", after_image="data/after.png")
        if item["comment"] == record["comment"]:
            item.update(case=case, source=record["source"])
        items.append(item)
        letter.extend([f"{len(items)}. **{item['title']}** (Δ{item['delta']}, {item['status']})",
                       f"   - City comment — {item['comment']}", f"   - Change — {item['summary']}",
                       f"   - Measured — {item['before']} → {item['after']}",
                       f"   - Clause — {item['clause']}", ""])
    letter.append("A licensed engineer reviews and seals all changes before construction.")
    out.parent.mkdir(parents=True, exist_ok=True)
    doc.saveas(out)
    (run / "response_letter.md").write_text("\n".join(letter) + "\n", encoding="utf-8")
    render(str(base), str(run / "before.png"))
    render(str(out), str(run / "after.png"))
    web_data.mkdir(parents=True, exist_ok=True)
    exports = {"plan_v1.dxf": out, "response_letter.md": run / "response_letter.md",
               "before.png": run / "before.png", "after.png": run / "after.png"}
    for name, src in exports.items():
        dest = web_data / name
        if src.resolve() != dest.resolve():
            copyfile(src, dest)
    fixed_count = sum(i["status"] == "fixed" for i in items)
    summary = {"sheet": base.stem, "counts": {"total": len(items), "fixed": fixed_count,
               "needs_engineer": len(items) - fixed_count}, "items": items,
               "before_image": "data/before.png", "after_image": "data/after.png"}
    (web_data / "summary.json").write_text(json.dumps(summary, ensure_ascii=False, indent=2) + "\n")
    return summary


if __name__ == "__main__":
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("base")
    parser.add_argument("fixed")
    parser.add_argument("--changes", required=True)
    parser.add_argument("-o", required=True)
    args = parser.parse_args()
    finish(args.base, args.fixed, args.changes, args.o)
    print(args.o)

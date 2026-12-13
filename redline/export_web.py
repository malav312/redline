"""Export the saved plan review for the static site: python -m redline.export_web."""
import json
import re
from collections import Counter
from pathlib import Path
from shutil import copyfile

from ezdxf.addons.drawing import Frontend, RenderContext, layout, svg
from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration
from ezdxf.math import BoundingBox2d

from redline.apply_fix import unwrap
from redline.checks import RULES, esmt_width, meter_at_row
from redline.clouds import bbox_of
from redline.sheet import get_tag, load

ROOT = Path(__file__).resolve().parents[1]


def read(path):
    return json.loads(path.read_text(encoding="utf-8"))


def draw_pair(docs, out):
    recordings = []
    frame = BoundingBox2d()
    config = Configuration(background_policy=BackgroundPolicy.WHITE, color_policy=ColorPolicy.COLOR)
    for doc in docs:
        backend = svg.SVGBackend()
        Frontend(RenderContext(doc), backend, config=config).draw_layout(doc.modelspace())
        bounds = backend.player().bbox()
        frame.extend([bounds.extmin, bounds.extmax])
        recordings.append(backend)

    frame.grow(frame.size.x * 0.015)
    page = layout.Page(frame.size.x, frame.size.y)
    for backend, name in zip(recordings, ("before", "after")):
        (out / f"{name}.svg").write_text(backend.get_string(page, render_box=frame), encoding="utf-8")
    return frame


def item_bounds(docs, ids):
    bounds = BoundingBox2d()
    for doc in docs:
        box = bbox_of(doc, ids)
        if box:
            bounds.extend([box[:2], box[2:]])
    if not bounds.has_data:
        raise ValueError(f"No sheet geometry for {ids}")
    bounds.grow(8)  # Model-space feet, including space around point-sized structures.
    return bounds


def item_box(bounds, frame):
    left, bottom = bounds.extmin
    right, top = bounds.extmax
    width, height = frame.size
    return [max(0, (left - frame.extmin.x) / width), max(0, (frame.extmax.y - top) / height),
            min(1, (right - frame.extmin.x) / width), min(1, (frame.extmax.y - bottom) / height)]


def optional_json(path):
    return read(path) if path.is_file() else None


def droid_stats(raw):
    if raw is None:
        return None
    usage = raw.get("usage") or {}
    inputs = [usage.get(key) for key in ("input_tokens", "cache_read_input_tokens",
                                         "cache_creation_input_tokens")]
    return {"model": next(iter(usage.get("by_model") or {}), None),
            "duration_ms": raw.get("duration_ms"), "output_tokens": usage.get("output_tokens"),
            "thinking_tokens": usage.get("thinking_tokens"),
            "input_tokens": sum(n for n in inputs if n is not None) if any(n is not None for n in inputs) else None,
            "session_id": raw.get("session_id"), "num_turns": raw.get("num_turns")}


def text_description(layer, content):
    preview = " ".join(content.split())[:60]
    if layer == "STAMPS":
        return f'public sewer permit block: "{preview}"'
    if layer == "NOTES":
        edition = re.search(r"\b(\d{4}) edition", content, re.I)
        if not edition:
            edition = re.search(r"\b([A-Z]{3}\d{4})\b", content)
        detail = f"{len(content.splitlines())} lines"
        if edition:
            detail += f", edition {edition[1]}"
        return f'standard utility notes: "{preview}" ({detail})'
    return f'label "{content}"'


def describe(entity, tag, measurements):
    layer, kind, eid = entity.dxf.layer, entity.dxftype(), tag["id"]
    if kind in ("TEXT", "MTEXT"):
        return text_description(layer, entity.plain_text())
    if layer == "SS-MAIN" and kind in ("LWPOLYLINE", "LINE"):
        if kind == "LINE":
            length = entity.dxf.start.distance(entity.dxf.end)
        else:
            points = list(entity.vertices_in_wcs())
            length = sum(a.distance(b) for a, b in zip(points, points[1:]))
        return f'{tag["size_in"]}" PVC  {tag["from"]} → {tag["to"]}  {length:.1f} ft'
    if kind == "INSERT":
        point = entity.dxf.insert
        at = f"at ({point.x:.1f}, {point.y:.1f})"
        if layer == "SS-MH":
            return f"manhole {eid} {at}"
        if layer == "W-METER":
            return f'meter {eid} (lot {tag["lot"]}) {at}, {measurements[eid]:.1f} ft outside the ROW'
    if layer == "SS-ESMT" and kind == "LWPOLYLINE":
        return f"easement {eid}  {measurements[eid]:.1f} ft wide"
    return f"{kind.lower()} {eid}"


def sheet_snapshot(doc):
    measurements = {r["entity_ids"][0]: r["measured"]
                    for check in (esmt_width, meter_at_row) for r in check(doc)}
    tagged, labels = {}, []
    for entity in doc.modelspace():
        tag = get_tag(entity)
        layer = entity.dxf.layer
        if tag.get("id"):
            tagged[tag["id"]] = dict(id=tag["id"], layer=layer,
                                     text=describe(entity, tag, measurements))
        elif layer != "REVISIONS" and entity.dxftype() in ("TEXT", "MTEXT"):
            labels.append((entity.dxf.insert.vec2, layer, entity.plain_text()))
    return tagged, labels


def cad_diff(snapshots, change, bounds, claimed):
    if change["status"] != "fixed":
        return []
    (before, old_labels), (after, new_labels) = snapshots
    ids = list(dict.fromkeys(change["before"]["entity_ids"] + change["changed_ids"]))
    layers = set(RULES[change["rule"]]["layers"])
    layers.update(sheet[eid]["layer"] for sheet in (before, after) for eid in ids if eid in sheet)
    # The final drawing includes other fixes, sometimes on the same layer.
    for eid in sorted((before.keys() ^ after.keys()) - claimed):
        if (before.get(eid) or after[eid])["layer"] in layers:
            ids.append(eid)

    removed, added, context = [], [], []
    for eid in ids:
        old, new = before.get(eid), after.get(eid)
        if old == new:
            if old:
                context.append(dict(op=" ", **old))
            continue
        if old:
            removed.append(dict(op="-", **old))
        if new:
            added.append(dict(op="+", **new))

    old, new = (Counter((layer, text) for point, layer, text in labels if bounds.inside(point))
                for labels in (old_labels, new_labels))
    for counts, op, lines in ((old - new, "-", removed), (new - old, "+", added)):
        for layer, content in counts.elements():
            lines.append(dict(op=op, id="", layer=layer, text=text_description(layer, content)))
    return (removed + added + context[:2])[:12]


def export(base=ROOT / "sheets/plan_v0.dxf", run=ROOT / "runs/plan_v0", out=ROOT / "web/data"):
    changes = read(run / "changes.json")
    v1 = next(run.glob("*_v1.dxf"))
    docs = [load(base), load(v1)]
    out.mkdir(parents=True, exist_ok=True)
    try:  # image paths in review.json are relative to the page in web/
        prefix = out.resolve().relative_to((ROOT / "web").resolve()).as_posix()
    except ValueError:
        prefix = "data"
    summaries = {i["task_id"]: i for i in read(out / "summary.json")["items"]}
    tasks = {t["task_id"]: t for t in read(run / "tasks.json")}
    frame = draw_pair(docs, out)
    snapshots = [sheet_snapshot(doc) for doc in docs]
    claimed = {eid for c in changes for eid in c["before"]["entity_ids"] + c["changed_ids"]}
    board = optional_json(run / "board.json") or {}
    items = []
    for change in changes:
        tid = change["task_id"]
        summary = summaries[tid]
        folder = run / tid
        raw = optional_json(folder / "droid.json")
        droid = unwrap(raw) if raw is not None else {}
        verdict = None
        result = optional_json(folder / "verdict.json")
        if result is not None:
            verdict = {"accepted": result["accepted"], "regressions": len(result["regressions"])}
        ids = (change["changed_ids"] if change["status"] == "fixed" else change["before"]["entity_ids"])
        if change["rule"] == "WS_SEPARATION" and change["status"] != "fixed":
            ids = ["EX-STORM-1"]  # the 6 ft pinch point is where WM-1 jogs around the storm culvert
        bounds = item_bounds(docs, ids)
        items.append({**change, "title": summary["title"], "task_title": tasks[tid]["title"],
                      "comment": summary["comment"], "case": summary.get("case"), "source": summary.get("source"),
                      "summary": droid.get("summary"), "script": droid.get("script"),
                      "needs_engineer": droid.get("needs_engineer"), "verdict": verdict,
                      "box": item_box(bounds, frame), "diff": cad_diff(snapshots, change, bounds, claimed),
                      "droid": droid_stats(raw),
                      "board": {"task_id": tid, "channel": board.get("channel"),
                                "state": board.get("tasks", {}).get(tid, {}).get("state"),
                                "agent": "redline-fixer"},
                      "sandbox": {**verdict, "rules_checked": len(RULES),
                                  "runner": "Vercel Sandbox"} if verdict is not None else None})
    fixed = sum(i["status"] == "fixed" for i in items)
    stats = [i["droid"] for i in items if i["droid"] is not None]
    durations = [d["duration_ms"] or 0 for d in stats]
    review = {"items": items, "counts": {"fixed": fixed, "needs_engineer": len(items) - fixed},
              "before_image": f"{prefix}/before.svg", "after_image": f"{prefix}/after.svg",
              "dxf": f"{prefix}/{v1.name}", "letter": f"{prefix}/response_letter.md",
              "sheet": "C-4.1" if "plan_b" in base.name else "C-4.0",
              "run": {"droids": len(stats), "total_duration_ms": sum(durations),
                      "longest_ms": max(durations, default=0),
                      "output_tokens": sum(d["output_tokens"] or 0 for d in stats),
                      "gateway": optional_json(run / "gateway.json"), "board_channel": board.get("channel")},
              "aspect": frame.size.x / frame.size.y}
    for src in (run / "response_letter.md", v1):
        copyfile(src, out / src.name)
    (out / "review.json").write_text(json.dumps(review, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
    return review


if __name__ == "__main__":
    import argparse
    p = argparse.ArgumentParser(description=__doc__)
    p.add_argument("--sheet", type=Path, default=ROOT / "sheets/plan_v0.dxf")
    p.add_argument("--out", type=Path, default=ROOT / "web/data")
    a = p.parse_args()
    export(a.sheet, ROOT / "runs" / a.sheet.stem, a.out)

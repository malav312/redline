"""Export the saved plan review for the static site: python -m redline.export_web."""
import json
from pathlib import Path
from shutil import copyfile

from ezdxf.addons.drawing import Frontend, RenderContext, layout, svg
from ezdxf.addons.drawing.config import BackgroundPolicy, ColorPolicy, Configuration
from ezdxf.math import BoundingBox2d

from redline.apply_fix import unwrap
from redline.clouds import bbox_of
from redline.sheet import load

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


def item_box(docs, ids, frame):
    bounds = BoundingBox2d()
    for doc in docs:
        box = bbox_of(doc, ids)
        if box:
            bounds.extend([box[:2], box[2:]])
    if not bounds.has_data:
        raise ValueError(f"No sheet geometry for {ids}")
    bounds.grow(8)  # Model-space feet, including space around point-sized structures.
    left, bottom = bounds.extmin
    right, top = bounds.extmax
    width, height = frame.size
    return [max(0, (left - frame.extmin.x) / width), max(0, (frame.extmax.y - top) / height),
            min(1, (right - frame.extmin.x) / width), min(1, (frame.extmax.y - bottom) / height)]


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
    items = []
    for change in changes:
        tid = change["task_id"]
        summary = summaries[tid]
        folder = run / tid
        droid = unwrap(read(folder / "droid.json"))
        verdict = None
        if "script" in droid or (folder / "verdict.json").exists():
            result = read(folder / "verdict.json")
            verdict = {"accepted": result["accepted"], "regressions": len(result["regressions"])}
        ids = (change["changed_ids"] if change["status"] == "fixed" else change["before"]["entity_ids"])
        if change["rule"] == "WS_SEPARATION" and change["status"] != "fixed":
            ids = ["EX-STORM-1"]  # the 6 ft pinch point is where WM-1 jogs around the storm culvert
        items.append({**change, "title": summary["title"], "task_title": tasks[tid]["title"],
                      "comment": summary["comment"], "case": summary.get("case"), "source": summary.get("source"),
                      "summary": droid.get("summary"), "script": droid.get("script"),
                      "needs_engineer": droid.get("needs_engineer"), "verdict": verdict,
                      "box": item_box(docs, ids, frame)})
    fixed = sum(i["status"] == "fixed" for i in items)
    review = {"items": items, "counts": {"fixed": fixed, "needs_engineer": len(items) - fixed},
              "before_image": f"{prefix}/before.svg", "after_image": f"{prefix}/after.svg",
              "dxf": f"{prefix}/{v1.name}", "letter": f"{prefix}/response_letter.md",
              "sheet": "C-4.1" if "plan_b" in base.name else "C-4.0",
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

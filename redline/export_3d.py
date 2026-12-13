"""Export the saved DXF pair for the browser cut-away: python -m redline.export_3d."""
import json
from pathlib import Path

from shapely.geometry import LineString, Polygon
from shapely.ops import nearest_points

from redline.sheet import get_tag, load

ROOT = Path(__file__).resolve().parents[1]
LAYERS = {
    "ROW": "LINE", "LOTS": "LWPOLYLINE", "SS-MAIN": "LWPOLYLINE",
    "SS-MH": "INSERT", "SS-ESMT": "LWPOLYLINE", "W-MAIN": "LWPOLYLINE",
    "W-SVC": "LINE", "W-METER": "INSERT", "EX-STORM": "LWPOLYLINE",
    "NOTES": "MTEXT", "STAMPS": "MTEXT", "ANNO": "TEXT",
}
ELEVATIONS = {"ground": 0, "SS-MAIN": -8, "SS-MH": [-9, 0], "W-MAIN": -4,
              "W-SVC": -4, "EX-STORM": [-7, -3], "W-METER": 0}


def geometry(path):
    doc = load(path)
    if doc.units != 2:
        raise ValueError(f"Expected a sheet in feet: {path}")
    entities = {}
    for e in doc.modelspace():
        layer = e.dxf.layer
        kind = e.dxftype()
        tag = get_tag(e)
        if LAYERS.get(layer) != kind or "id" not in tag:
            continue
        if kind == "LINE":
            points = [e.dxf.start, e.dxf.end]
        elif kind == "LWPOLYLINE":
            points = e.get_points("xy")
        else:
            points = [e.dxf.insert]
        if "size_in" in tag:
            tag["size_in"] = float(tag["size_in"])
        if kind in ("TEXT", "MTEXT"):
            tag["text"] = e.plain_text()
        if kind == "MTEXT":
            tag.update(width=e.dxf.width, char_height=e.dxf.char_height)
        entities[tag["id"]] = dict(tag, layer=layer, points=[[p[0], p[1]] for p in points])
    edges = [e["points"] for e in entities.values() if e["layer"] == "ROW"]
    return {"entities": entities, "row_band": edges[0] + edges[1][::-1]}


def separation(entities, check):
    water_id = next(i for i in check["entity_ids"] if entities.get(i, {}).get("layer") == "W-MAIN")
    water = LineString(entities[water_id]["points"])
    # Split segments can acquire new IDs after the review snapshot was recorded.
    sewers = [(LineString(e["points"]), e["id"]) for e in entities.values() if e["layer"] == "SS-MAIN"]
    line, sewer_id = min(sewers, key=lambda pair: water.distance(pair[0]))
    near_water, near_sewer = nearest_points(water, line)
    storm = next((e for e in entities.values() if e["layer"] == "EX-STORM"), None)
    if storm:
        # When a whole parallel reach ties, dimension its point nearest the culvert centre.
        anchor = nearest_points(Polygon(storm["points"]).centroid, water)[1]
        opposite = nearest_points(anchor, line)[1]
        if abs(anchor.distance(opposite) - near_water.distance(near_sewer)) < 1e-6:
            near_water, near_sewer = anchor, opposite
    return {"entity_ids": [water_id, sewer_id], "points": [near_water.coords[0], near_sewer.coords[0]]}


def export(base=ROOT / "sheets/plan_v0.dxf", revised=ROOT / "runs/plan_v0/plan_v1.dxf",
           review=ROOT / "web/data/review.json", out=ROOT / "web/data/scene.json"):
    if not revised.is_file():
        raise FileNotFoundError(f"Revised DXF is missing: {revised}")
    versions = {"before": geometry(base), "after": geometry(revised)}
    items = []
    for source in json.loads(review.read_text(encoding="utf-8"))["items"]:
        item = {k: source[k] for k in ("delta", "rule", "status", "title", "changed_ids")}
        for version, model in versions.items():
            check = source[version]
            item[version] = {k: check[k] for k in ("entity_ids", "measured", "limit", "units", "message")}
            if item["rule"] == "WS_SEPARATION":
                item[version]["dimension"] = separation(model["entities"], check)
        items.append(item)
    scene = dict(units="ft", depths="schematic", elevations=ELEVATIONS, versions=versions, items=items)
    out.write_text(json.dumps(scene, indent=2, ensure_ascii=False) + "\n", encoding="utf-8")


if __name__ == "__main__":
    try:
        export()
    except FileNotFoundError as error:
        raise SystemExit(str(error))

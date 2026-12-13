"""Deterministic checks for the Redline utility sheet."""
import argparse
import json
import math
from pathlib import Path

import yaml
from shapely.affinity import rotate, translate
from shapely.geometry import LineString, Point, Polygon

from redline.sheet import by_layer, find, get_tag, load

ROOT = Path(__file__).resolve().parent.parent
RULES = {r["id"]: r for r in yaml.safe_load((ROOT / "redline/rules.yaml").read_text())["rules"]}


def _entities(doc, layer, kind):
    return (e for e in by_layer(doc, layer) if e.dxftype() == kind)


def _line(entity):
    return LineString(entity.get_points("xy"))


def _result(rule, passed, measured, limit, units, ids, message):
    result = dict(rule=rule, status="pass" if passed else "fail", measured=measured,
                  limit=limit, units=units, clause=RULES[rule]["clause"],
                  entity_ids=ids, message=message)
    if RULES[rule].get("engineer_only"):
        result["engineer_only"] = True
    return result


def _limit(rule, size, key):
    return next(row[key] for row in RULES[rule]["limits"] if row["min_in"] <= size <= row["max_in"])


def mh_spacing(doc):
    rule = "MH_SPACING"
    for segment in _entities(doc, "SS-MAIN", "LWPOLYLINE"):
        tag = get_tag(segment)
        a, b = tag["from"], tag["to"]
        size = float(tag["size_in"])
        limit = _limit(rule, size, "max_ft")
        line = _line(segment)
        manholes = [find(doc, mid) for mid in (a, b)]
        ids = [a, b, tag["id"]]
        if any(mh is None or mh.dxftype() != "INSERT" or mh.dxf.layer != "SS-MH"
               for mh in manholes):
            yield _result(rule, False, None, limit, "ft", ids, f"{tag['id']} is missing a manhole.")
            continue
        start, end = (Point(mh.dxf.insert.vec2) for mh in manholes)
        if max(line.distance(start), line.distance(end)) > 1e-8:
            yield _result(rule, False, None, limit, "ft", ids,
                          f"{tag['id']} does not connect both tagged manholes.")
            continue
        length = abs(line.project(end) - line.project(start))
        yield _result(rule, length <= limit, length, limit, "ft", ids,
                      f"{a} to {b} is {length:.1f} ft along the {size:g} in main; max {limit} ft.")


def _width(polygon, main):
    widths = []
    for a, b in zip(main.coords, list(main.coords)[1:]):
        # Put this main leg on the x axis. A vertical slice then measures width.
        dx, dy = b[0] - a[0], b[1] - a[1]
        local = rotate(translate(polygon, -a[0], -a[1]), -math.atan2(dy, dx),
                       origin=(0, 0), use_radians=True)
        length = math.hypot(dx, dy)
        axis = LineString([(0, 0), (length, 0)])
        overlap = local.intersection(axis)
        if overlap.length == 0:
            continue
        bottom, top = local.bounds[1], local.bounds[3]
        stations = {0, length}
        stations.update(x for x, _ in local.exterior.coords if 0 < x < length)
        parts = getattr(overlap, "geoms", [overlap])
        for part in parts:
            stations.update(x for x, _ in part.coords)
        stations = sorted(stations)
        for left, right in zip(stations, stations[1:]):
            if not local.covers(Point((left + right) / 2, 0)):
                continue
            # Width is linear between vertex stations. Extrapolate from inside
            # the interval to capture both sides of a step in a concave polygon.
            samples = []
            for fraction in (0.25, 0.75):
                x = left + fraction * (right - left)
                cut = local.intersection(LineString([(x, bottom), (x, top)]))
                samples.append(next(s.length for s in getattr(cut, "geoms", [cut])
                                    if s.covers(Point(x, 0))))
            low, high = sorted(samples)
            widths.append(low - (high - low) / 2)
    return max(0.0, min(widths, default=0.0))


def esmt_width(doc):
    rule = "ESMT_WIDTH"
    for easement in _entities(doc, "SS-ESMT", "LWPOLYLINE"):
        tag = get_tag(easement)
        main = find(doc, tag["main"])
        limit = _limit(rule, float(get_tag(main)["size_in"]), "min_ft")
        width = _width(Polygon(easement.get_points("xy")), _line(main))
        yield _result(rule, width >= limit - 1e-9, width, limit, "ft", [tag["id"], tag["main"]],
                      f"{tag['id']} is {width:.1f} ft wide across {tag['main']}; min {limit} ft.")


def meter_at_row(doc):
    rule = "METER_AT_ROW"
    south, north = sorted(e.dxf.start.y for e in _entities(doc, "ROW", "LINE"))
    limit = RULES[rule]["tolerance_ft"]
    for meter in _entities(doc, "W-METER", "INSERT"):
        mid = get_tag(meter)["id"]
        y = meter.dxf.insert.y
        distance = max(south - y, y - north, 0.0)
        yield _result(rule, distance <= limit, distance, limit, "ft", [mid],
                      f"{mid} is {distance:g} ft outside the ROW band; tolerance {limit} ft.")


def _text_result(doc, rule, expected_id):
    config = RULES[rule]
    reference = " ".join((ROOT / config["reference"]).read_text(encoding="utf-8").split())
    layer, = config["layers"]
    entities = list(_entities(doc, layer, "MTEXT"))
    matches = [e for e in entities if " ".join(e.plain_text(fast=False).split()) == reference]
    passed = bool(matches)
    ids = [get_tag(e).get("id", expected_id) for e in matches or entities] or [expected_id]
    description = "matches" if passed else "does not match"
    return _result(rule, passed, int(passed), 1, "match", ids,
                   f"{layer} {description} {config['reference']}.")


def permit_block(doc):
    yield _text_result(doc, "PERMIT_BLOCK", "STAMP-SEWER")


def notes_current(doc):
    yield _text_result(doc, "NOTES_CURRENT", "NOTES-1")


def ws_separation(doc):
    rule = "WS_SEPARATION"
    limit = RULES[rule]["min_ft"]
    sewers = [(get_tag(e)["id"], _line(e)) for e in _entities(doc, "SS-MAIN", "LWPOLYLINE")]
    for water in _entities(doc, "W-MAIN", "LWPOLYLINE"):
        wid = get_tag(water)["id"]
        line = _line(water)
        distance, sid = min((line.distance(sewer), sid) for sid, sewer in sewers)
        yield _result(rule, distance >= limit, distance, limit, "ft", [wid, sid],
                      f"{wid} is {distance:.1f} ft from {sid}; min {limit} ft.")


CHECKS = {f.__name__.upper(): f for f in
          (mh_spacing, esmt_width, meter_at_row, permit_block, notes_current, ws_separation)}


def run_all(doc) -> list[dict]:
    return [result for rule in RULES for result in CHECKS[rule](doc)]


def main():
    parser = argparse.ArgumentParser(description=__doc__)
    parser.add_argument("dxf")
    parser.add_argument("--only", choices=RULES)
    args = parser.parse_args()
    doc = load(args.dxf)
    results = list(CHECKS[args.only](doc)) if args.only else run_all(doc)
    print(json.dumps({"sheet": args.dxf, "results": results}, ensure_ascii=False))
    return int(any(r["status"] == "fail" for r in results))


if __name__ == "__main__":
    raise SystemExit(main())

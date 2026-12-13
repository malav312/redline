"""Revision marks in model-space feet."""
from math import ceil

from ezdxf import bbox as dxf_bbox
from ezdxf.enums import TextEntityAlignment

from redline.sheet import get_tag


def bbox_of(doc, ids):
    """Return (left, bottom, right, top), or None if no matching geometry exists."""
    wanted = set(ids)
    bounds = dxf_bbox.extents(
        e for e in doc.modelspace() if get_tag(e).get("id") in wanted
    )
    if bounds.has_data:
        return (bounds.extmin.x, bounds.extmin.y, bounds.extmax.x, bounds.extmax.y)
    return None


def revision_cloud(msp, bbox, delta_no, layer="REVISIONS"):
    if layer not in msp.doc.layers:
        msp.doc.layers.add(layer, color=1)
    attrs = {"layer": layer, "color": 1}
    left, bottom, right, top = bbox
    left, bottom, right, top = left - 6, bottom - 6, right + 6, top + 6
    corners = [(left, bottom), (right, bottom), (right, top), (left, top)]
    vertices = []
    # Positive bulges on this counterclockwise path scallop out from the box.
    for (x, y), (x2, y2) in zip(corners, corners[1:] + corners[:1]):
        count = ceil((abs(x2 - x) + abs(y2 - y)) / 12)
        for i in range(count):
            vertices.append((x + (x2 - x) * i / count, y + (y2 - y) * i / count, 0.55))
    cloud = msp.add_lwpolyline(vertices, format="xyb", close=True, dxfattribs=attrs)
    cx = right + 14
    half = max(8, 3 * len(str(delta_no)) + 4)
    msp.add_lwpolyline([(cx - half, top), (cx + half, top), (cx, top + 14)],
                       close=True, dxfattribs=attrs)
    msp.add_text(str(delta_no), height=4, dxfattribs=attrs).set_placement(
        (cx, top + 4.6), align=TextEntityAlignment.MIDDLE_CENTER
    )
    return cloud

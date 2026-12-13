"""Shared helpers for reading and tagging Redline plan sheets. See SHEET_SPEC.md."""
from __future__ import annotations

from typing import Iterator

import ezdxf
from ezdxf.document import Drawing
from ezdxf.entities import DXFEntity

APPID = "REDLINE"


def ensure_appid(doc: Drawing) -> None:
    if APPID not in doc.appids:
        doc.appids.new(APPID)


def set_tag(entity: DXFEntity, **kv) -> DXFEntity:
    """Attach `key=value;...` XDATA under the REDLINE appid (replaces any existing tag)."""
    ensure_appid(entity.doc)
    text = ";".join(f"{k}={v}" for k, v in kv.items())
    entity.set_xdata(APPID, [(1000, text)])
    return entity


def get_tag(entity: DXFEntity) -> dict[str, str]:
    if not entity.has_xdata(APPID):
        return {}
    out: dict[str, str] = {}
    for code, value in entity.get_xdata(APPID):
        if code == 1000:
            for part in str(value).split(";"):
                if "=" in part:
                    k, v = part.split("=", 1)
                    out[k] = v
    return out


def by_layer(doc: Drawing, layer: str) -> Iterator[DXFEntity]:
    for e in doc.modelspace():
        if e.dxf.layer == layer:
            yield e


def find(doc: Drawing, entity_id: str) -> DXFEntity | None:
    for e in doc.modelspace():
        if get_tag(e).get("id") == entity_id:
            return e
    return None


def load(path: str) -> Drawing:
    return ezdxf.readfile(path)

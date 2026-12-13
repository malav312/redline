# Sheet contract

Every part of Redline (generator, checks, Droid edits, renderer, page) reads and writes the plan sheet through this contract. Change it only on `main`, and tell every parallel task.

## Units and coordinates

- Model space, units are **feet**. `$INSUNITS = 2` (feet).
- The street runs west to east along x. North is +y.
- Right-of-way (ROW) is the band `0 <= y <= 60`. Street centreline is `y = 30`.

## Layers

| Layer | Entities | Meaning |
| --- | --- | --- |
| `ROW` | 2 LINEs | Right-of-way lines at y = 0 and y = 60 |
| `LOTS` | closed LWPOLYLINEs + TEXT | Townhome lots north of the ROW |
| `SS-MAIN` | LWPOLYLINE per pipe segment | Sanitary sewer main, one polyline per manhole-to-manhole segment |
| `SS-MH` | INSERT of block `MH` | Sanitary manholes |
| `SS-ESMT` | closed LWPOLYLINE | Permanent sewer easement outside the ROW |
| `W-MAIN` | LWPOLYLINE | Public water main |
| `W-SVC` | LINEs | Water services from main to meter |
| `W-METER` | INSERT of block `METER` | Water meters |
| `EX-STORM` | closed LWPOLYLINE + TEXT | Existing storm box culvert (do not move) |
| `NOTES` | one MTEXT | Standard utility notes |
| `STAMPS` | MTEXT per stamp | City permit blocks |
| `TITLE` | LINEs + TEXT | Title block and sheet border |
| `ANNO` | TEXT | Labels (pipe size, lengths, ids) |
| `REVISIONS` | LWPOLYLINE clouds + TEXT | Revision clouds and delta numbers (added by `finish.py`) |

## Entity identity (XDATA)

Every entity a check or a Droid needs to find carries XDATA under appid `REDLINE`, a single string `(1000, "key=value;key=value")`:

- `id` — stable id: `MH-1`…, `SS-1`… (segment from MH-n to MH-n+1), `ESMT-1`, `WM-1`, `M-1`…, `STAMP-SEWER`, `NOTES-1`, `EX-STORM-1`.
- `size_in` — pipe diameter in inches, on `SS-MAIN` and `W-MAIN` polylines.
- `from`, `to` — manhole ids on `SS-MAIN` segments.
- `lot` — lot number on meters.

Use `redline.sheet.get_tag(entity)` / `set_tag(entity, **kv)` / `find(doc, id)` / `by_layer(doc, layer)` from `redline/sheet.py`; do not parse XDATA by hand.

Block insertions (`MH`, `METER`): the INSERT point is the structure's centre.

## Files

- `sheets/plan_v0.dxf` — generated sheet with the planted problems (`python -m redline.make_sheet`).
- `sheets/*.png` — renders (`python -m redline.render sheets/plan_v0.dxf`).
- `redline/rules.yaml` — rule ids, limits and clauses.

## Check result shape (JSON)

```json
{"rule": "MH_SPACING", "status": "fail", "measured": 460.0, "limit": 400.0, "units": "ft",
 "clause": "§3.2 Sewer Design – Public ¶3.A, p. 76", "entity_ids": ["MH-2", "MH-3", "SS-2"],
 "message": "MH-2 to MH-3 is 460.0 ft along an 8 in main; max 400 ft."}
```

`python -m redline.checks <dxf>` prints `{"sheet": "<path>", "results": [ ... ]}`, one result per rule instance (per segment, per meter, etc.).

## Planted problems in plan_v0

| Rule | Where | Planted value |
| --- | --- | --- |
| MH_SPACING | SS-2 (MH-2 → MH-3), 8 in | 460 ft (max 400) |
| ESMT_WIDTH | ESMT-1 around SS-4, 12 in | 20 ft wide (min 30) |
| METER_AT_ROW | M-4 | 15 ft north of the ROW line |
| PERMIT_BLOCK | STAMPS | public sewer stamp missing |
| NOTES_CURRENT | NOTES-1 | older note text (`fixtures/old_note.txt`) |
| WS_SEPARATION | WM-1 near EX-STORM-1 | 6 ft from the sewer (min 10); engineer-only |

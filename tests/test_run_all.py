from redline.run_all import after_of, reply_text

TASK = {"rule": "MH_SPACING", "result": {"rule": "MH_SPACING", "status": "fail", "measured": 460.0, "limit": 400,
        "units": "ft", "clause": "§3.2 ¶3.A", "entity_ids": ["MH-2", "MH-3", "SS-2"]}}
VERDICT = {"accepted": True, "regressions": [], "changed_ids": ["MH-2A", "SS-2a", "SS-2b"], "target_after": [
    {"status": "pass", "measured": 270, "units": "ft", "entity_ids": ["MH-1", "MH-2", "SS-1"]},
    {"status": "pass", "measured": 230, "units": "ft", "entity_ids": ["MH-2", "MH-2A", "SS-2a"]},
    {"status": "pass", "measured": 231, "units": "ft", "entity_ids": ["MH-2A", "MH-3", "SS-2b"]}]}


def test_after_is_worst_new_piece_not_a_neighbour():
    assert after_of(TASK, VERDICT)["measured"] == 231


def test_reply_texts():
    assert "460 ft → 231 ft" in reply_text(TASK, {"summary": "x"}, VERDICT)
    assert reply_text(TASK, {"needs_engineer": "Move WM-1?"}, {}).startswith("Needs the engineer: Move WM-1?")
    rejected = dict(VERDICT, accepted=False, regressions=[{}])
    assert "1 other check(s) broke" in reply_text(TASK, {}, rejected)

import json
import pathlib
import sys

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import ledger  # noqa: E402


def check(id_, value, limit, ok):
    return {"module": "m", "id": id_, "req": id_.split()[0], "name": id_, "value": value, "limit": limit,
            "unit": "W", "ok": ok, "margin": abs(limit - value) * (1 if ok else -1),
            "margin_pct": 100 * abs(limit - value) / limit * (1 if ok else -1)}


def ledger_with(*checks):
    return {"checks": list(checks), "assumptions": [], "copper": None, "spine": None, "parts": None,
            "drc": {"skipped": "test"}}


def test_rounding_hides_float_noise():
    assert ledger.rnd(0.1 + 0.2) == ledger.rnd(0.3)
    assert ledger.rnd(50.4567) == 50.46


def test_no_change_says_so():
    L = ledger_with(check("PB-10 spine", 0.12, 0.14, True))
    assert "no change" in ledger.diff(L, L)


def test_new_failure_is_red_and_fix_is_green():
    before = ledger_with(check("PB-10 spine", 0.12, 0.14, True))
    after = ledger_with(check("PB-10 spine", 0.19, 0.14, False))
    assert "🔴 | check PB-10 spine | 0.12 / 0.14 W | 0.19 / 0.14 W" in ledger.diff(before, after)
    assert "🟢 | check PB-10 spine" in ledger.diff(after, before)


def test_still_failing_is_orange_not_red():
    before = ledger_with(check("PB-10 spine", 0.19, 0.14, False))
    after = ledger_with(check("PB-10 spine", 0.2, 0.14, False))
    out = ledger.diff(before, after)
    assert "🟠 | check PB-10 spine" in out and "🔴" not in out


def test_added_and_removed_checks_show():
    a = ledger_with(check("X-01 a", 1, 2, True))
    b = ledger_with(check("X-02 b", 1, 2, True))
    d = ledger.diff(a, b)
    assert "| check X-01 a | 1 / 2 W | — |" in d and "| check X-02 b | — | 1 / 2 W |" in d


def test_board_hash_ignores_line_endings(tmp_path):
    p = tmp_path / "b.kicad_pcb"
    p.write_bytes(b"(a\r\n b)\r\n")
    lf = tmp_path / "lf.kicad_pcb"
    lf.write_bytes(b"(a\n b)\n")
    assert ledger.board_hashes(p) == ledger.board_hashes(lf)


def test_calc_checks_cover_every_module():
    rows, _ = ledger.calc_checks()
    assert {"power_budget", "power_output", "stepper"} <= {r["module"] for r in rows}
    assert len({r["id"] for r in rows}) == len(rows)


def test_committed_ledger_is_valid_json():
    L = json.loads(ledger.OUT_JSON.read_text(encoding="utf-8"))
    assert L["checks"] and "parts" in L
    assert ledger.markdown(L).startswith("# Design ledger")

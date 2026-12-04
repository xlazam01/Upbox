import pathlib
import py_compile
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).resolve().parent.parent))
import handpatch as hp  # noqa: E402

HEAD = '[[entry]]\nn = 1\ndate = 2026-11-14\ncommit = "1aa8890"\nkind = "manual"\nsummary = "start"\n'


@pytest.fixture
def folder(tmp_path):
    d = tmp_path / "patches"
    d.mkdir()
    (d / "applied.toml").write_text(HEAD, encoding="utf-8")
    return d


def probs(d, repo=None):
    return hp.problems(d / "applied.toml", d, repo or d)


def test_committed_history_is_consistent():
    assert hp.problems() == []


def test_append_round_trips_and_numbers_on(folder, monkeypatch):
    log = folder / "applied.toml"
    monkeypatch.setattr(hp, "PATCHES", folder)
    assert hp.append("manual", 'routing "session" 5', log=log) == 2
    e = hp.load(log)[-1]
    assert e["n"] == 2 and e["kind"] == "manual" and e["summary"] == 'routing "session" 5' and e["commit"] == ""
    assert probs(folder) == []


def test_patch_file_not_in_the_log_fails(folder):
    (folder / "002_move_r1.py").write_text("", encoding="utf-8")
    assert any("002_move_r1.py: not in" in p for p in probs(folder))


def test_badly_named_file_fails(folder):
    (folder / "fix2.py").write_text("", encoding="utf-8")
    assert any("NNN_slug.py" in p for p in probs(folder))


def test_entry_without_its_file_fails(folder):
    (folder / "applied.toml").write_text(
        HEAD + '\n[[entry]]\nn = 2\ndate = 2026-11-15\ncommit = ""\nkind = "patch"\nfile = "002_gone.py"\nsummary = "x"\n',
        encoding="utf-8")
    assert any("'002_gone.py' is not in" in p for p in probs(folder))


def test_gap_in_numbers_fails(folder):
    (folder / "applied.toml").write_text(HEAD.replace("n = 1", "n = 2"), encoding="utf-8")
    assert any("without gaps" in p for p in probs(folder))


def test_new_patch_takes_the_next_number_and_compiles(folder, monkeypatch, tmp_path):
    monkeypatch.setattr(hp, "PATCHES", folder)
    monkeypatch.setattr(hp, "LOG", folder / "applied.toml")
    monkeypatch.setattr(hp, "REPO", tmp_path)
    hp.cmd_new("move_r1")
    p = folder / "002_move_r1.py"
    py_compile.compile(str(p), doraise=True)
    assert any("002_move_r1.py: not in" in x for x in probs(folder))   # until apply --write logs it


def test_every_tidy_script_is_in_the_readme():
    readme = (hp.TIDY / "README.md").read_text(encoding="utf-8")
    missing = [p.name for p in hp.TIDY.glob("*.py") if f"`{p.name}`" not in readme]
    assert not missing, f"hw/tools/tidy holds reusable tools only; list these in its README or make them patches: {missing}"

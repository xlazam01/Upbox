import pathlib
import sys

import pytest

sys.path.insert(0, str(pathlib.Path(__file__).parent.parent))
sys.path.insert(0, str(pathlib.Path(__file__).parent))

from builder import clean_design  # noqa: E402
from schcheck import model, rules  # noqa: E402


@pytest.fixture
def design():
    return clean_design()


@pytest.fixture
def check(tmp_path):
    """Write a design, load it and return the set of rule IDs it violates (and the violations)."""
    def run(d):
        d.write(tmp_path)
        project = model.load(tmp_path / f"{d.name}.kicad_pro")
        project.req_dir = tmp_path / "req"
        found = rules.run(project)
        return {v.rule for v in found}, found
    return run

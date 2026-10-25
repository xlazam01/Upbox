import pathlib
import sys

import pytest

HERE = pathlib.Path(__file__).parent
sys.path[:0] = [str(HERE.parent), str(HERE.parent.parent / "schcheck"), str(HERE)]


@pytest.fixture(scope="session")
def fixture_dir(tmp_path_factory):
    import example_design
    out = tmp_path_factory.mktemp("fixture")
    example_design.project().write(out)
    return out

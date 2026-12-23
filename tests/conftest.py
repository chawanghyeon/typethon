import os
import shlex
import sys
from pathlib import Path

import pytest

sys.path.insert(0, str(Path(__file__).parent))
os.environ["CFLAGS"] = shlex.join(dict.fromkeys([*shlex.split(os.environ.get("CFLAGS", "")), "-Werror"]))


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--bless", action="store_true", help="rewrite tests/ui/AREA/*.err with the errors the compiler gives"
    )


def pytest_collection_modifyitems(items: list[pytest.Item]) -> None:
    part, _, parts = os.environ.get("TYPETHON_PART", "1/1").partition("/")
    items[:] = items[int(part) - 1 :: int(parts)]


@pytest.fixture
def bless(request: pytest.FixtureRequest) -> bool:
    return bool(request.config.getoption("--bless"))

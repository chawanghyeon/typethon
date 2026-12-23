import os
import shlex
import sys
from collections.abc import Generator
from pathlib import Path

import pluggy
import pytest

sys.path.insert(0, str(Path(__file__).parent))

from support import cache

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


def record_of(item: pytest.Item) -> Path | None:
    if not isinstance(item, pytest.Function) or item.config.getoption("--bless"):
        return None
    callspec = getattr(item, "callspec", None)
    return cache.passed_before(item.nodeid, callspec.params.values() if callspec else ())


@pytest.hookimpl(tryfirst=True)
def pytest_pyfunc_call(pyfuncitem: pytest.Function) -> bool | None:
    record = record_of(pyfuncitem)
    return True if record is not None and cache.load(record) is not None else None


@pytest.hookimpl(hookwrapper=True)
def pytest_runtest_call(item: pytest.Item) -> Generator[None, pluggy.Result[None], None]:
    outcome = yield
    record = record_of(item)
    if record is not None:
        cache.PENDING[record] = b"passed"
    cache.settle(outcome.excinfo is None)


def pytest_sessionfinish(session: pytest.Session) -> None:
    if not hasattr(session.config, "workerinput"):
        cache.prune()

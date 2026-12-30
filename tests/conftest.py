import os
import shlex
import signal
import sys
from collections.abc import Generator
from pathlib import Path

import pluggy
import pytest

sys.path.insert(0, str(Path(__file__).parent / "packages"))
sys.path.insert(0, str(Path(__file__).parent))

from support import cache, chosen, grouped

os.environ["CFLAGS"] = shlex.join(dict.fromkeys([*shlex.split(os.environ.get("CFLAGS", "")), "-Werror"]))
os.environ["TYPETHON_TEST_CACHE"] = str(cache.FOLDER)
os.environ["XDG_CACHE_HOME"] = str(cache.FOLDER / "home")
if signal.getsignal(signal.SIGINT) is signal.SIG_IGN:
    signal.signal(signal.SIGINT, signal.default_int_handler)


def pytest_addoption(parser: pytest.Parser) -> None:
    parser.addoption(
        "--bless", action="store_true", help="rewrite tests/ui/AREA/*.err with the errors the compiler gives"
    )
    parser.addoption("--changed", action="append", default=[], help="run what a commit of this file is checked with")


def case_given(item: pytest.Item) -> Path | None:
    callspec = getattr(item, "callspec", None)
    return next((v for v in callspec.params.values() if isinstance(v, Path)), None) if callspec else None


def keep_chosen(items: list[pytest.Item], changed: list[str]) -> None:
    grouped.CHOSEN.update(cases := chosen.cases(changed))
    items[:] = [
        item
        for item in items
        if chosen.wanted(item.nodeid.partition("::")[0], item.name.partition("[")[0], case_given(item), changed, cases)
    ]


def pytest_collection_modifyitems(config: pytest.Config, items: list[pytest.Item]) -> None:
    if changed := config.getoption("--changed"):
        keep_chosen(items, changed)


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


def pytest_sessionstart(session: pytest.Session) -> None:
    if not hasattr(session.config, "workerinput"):
        cache.claim()


def pytest_sessionfinish(session: pytest.Session) -> None:
    if not hasattr(session.config, "workerinput"):
        cache.prune()

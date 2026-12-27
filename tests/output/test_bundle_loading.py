from pathlib import Path

import pytest
from support.native import run_importing, write_files
from support.sanitized_module import sanitized_flags, with_sanitizer
from support.wheels import unpacked

from typethon import driver

PROJECT = """[project]
name = "proj"
version = "1"

[tool.typethon]
modules = [LISTED]
"""
EDGES = {
    "edges/__init__.py": "",
    "edges/held.py": 'print("held loads")\ncount = 5\nnames = ["first"]\n',
    "edges/first.py": "from edges import held\n\n\ndef get() -> int:\n    return held.count + len(held.names)\n",
    "edges/second.py": "from . import held\n\n\ndef get() -> str:\n    return held.names[0]\n",
}
EDGES_CALLER = """import sys
import edges.first
print("edges.held" in sys.modules, edges.first.get())
import edges.second
print(edges.second.get())
"""
NAMES = {
    "names/__init__.py": "from names.core import run\n",
    "names/core.py": "def run(n: int) -> int:\n    return n + 1\n",
    "names/run.py": "def go(n: int) -> int:\n    return n * 10\n",
    "names/user.py": "from names import run\n\n\ndef get(n: int) -> int:\n    return run(n)\n",
    "names/left.py": "LIMIT = 1\n\n\ndef _load(s: str) -> str:\n    return f'left {s} {LIMIT}'\n",
    "names/right.py": "LIMIT = 2\n\n\ndef _load(s: str) -> str:\n    return f'right {s} {LIMIT}'\n",
    "names/facade.py": """from names.left import LIMIT as left_limit, _load as load_left
from names.right import LIMIT as right_limit, _load as load_right

__all__ = ["load_left", "load_right", "left_limit", "right_limit", "load", "MADE"]
MADE = "left" "__in_" "load"


def load(s: str) -> str:
    return load_left(s) + load_right(s) + MADE
""",
}
NAMES_CALLER = """import pickle
import names.user
print(names.user.get(1))
from names import facade
import names.run
print(names.user.get(2), names.run.go(2))
print(facade.load_left("a"), facade.load_right("a"), facade.load("b"), facade.left_limit, facade.right_limit)
print(facade.load_left.__module__, facade.load_left.__name__, facade.load.__module__, hasattr(facade, "_load"))
print(pickle.loads(pickle.dumps(facade.load_right))("c"))
"""
ABOVE = {
    "above/__init__.py": "",
    "above/user.py": 'print("user starts")\nfrom above.sub.mode import mode\n\nprint("user ends", mode())\n',
    "above/sub/__init__.py": 'import os\n\nprint("sub loads")\nos.environ["ABOVE_MODE"] = "fast"\n',
    "above/sub/mode.py": """import os

MODE = os.environ.get("ABOVE_MODE", "none")


def mode() -> str:
    return MODE
""",
    "above/late.py": """print("late starts")
from above.bad.one import one

print("late ends", one())


def get() -> int:
    return one()
""",
    "above/bad/__init__.py": """import sys

if not hasattr(sys, "above_ready"):
    raise RuntimeError("not ready")
""",
    "above/bad/one.py": "def one() -> int:\n    return 1\n",
}
ABOVE_CALLER = """import sys
import above.user
try:
    import above.late
except RuntimeError as e:
    print("raised", e, "above.late" in sys.modules)
sys.above_ready = True
import above.late
print(above.late.get())
"""
WAITS = {
    "waits/__init__.py": "",
    "waits/slow.py": """import os
import time


def _answered() -> bool:
    with open(os.environ["WAITS_FLAG"] + "-begun", "w") as f:
        f.write("slow")
    for _ in range(1000):
        if os.path.exists(os.environ["WAITS_FLAG"]):
            return True
        time.sleep(0.01)
    return False


FOUND = _answered()
print("slow now")


def found() -> bool:
    return FOUND
""",
    "waits/quick.py": "def get() -> int:\n    return 2\n",
    "waits/both.py": "import waits.quick\nimport waits.slow\n\n\ndef get() -> int:\n    return waits.quick.get()\n",
}
WAITS_CALLER = """import os, sys, tempfile, threading
real = sys.stdout


class Writer:
    def write(self, s):
        if "now" in s:
            import waits.quick
            real.write(f"[{waits.quick.get()}]")
        return real.write(s)

    def flush(self):
        real.flush()


def answer():
    import waits.quick
    with open(os.environ["WAITS_FLAG"], "w") as f:
        f.write(str(waits.quick.get()))


sys.stdout = Writer()
with tempfile.TemporaryDirectory() as folder:
    os.environ["WAITS_FLAG"] = os.path.join(folder, "flag")
    started = [threading.Thread(target=answer), threading.Thread(target=lambda: __import__("waits.both"))]
    for t in started:
        t.start()
    import waits.slow, waits.both
    for t in started:
        t.join()
print(waits.slow.found(), waits.both.get())
"""
BEHIND_CALLER = """import os, tempfile, threading, time


def flag():
    time.sleep(0.5)
    open(os.environ["WAITS_FLAG"], "w").close()


with tempfile.TemporaryDirectory() as folder:
    os.environ["WAITS_FLAG"] = os.path.join(folder, "flag")
    started = [threading.Thread(target=lambda: __import__("waits.both")), threading.Thread(target=flag)]
    started[0].start()
    while not os.path.exists(os.environ["WAITS_FLAG"] + "-begun"):
        time.sleep(0.01)
    started[1].start()
    import waits.slow
    for t in started:
        t.join()
import waits.both
print(waits.slow.found(), waits.both.get())
"""
DOTTED = {
    "dots/__init__.py": "",
    "dots/b_c.py": "def one() -> int:\n    return 1\n",
    "dots/two.py": "from dots.b_c import one\n\n\ndef two() -> int:\n    return one() + 1\n",
    "dots_b/__init__.py": "",
    "dots_b/c.py": "def ten() -> int:\n    return 10\n",
    "dots_b/d.py": "from dots_b.c import ten\n\n\ndef twenty() -> int:\n    return ten() * 2\n",
}
DOTTED_CALLER = """import dots.two, dots_b.d, dots.b_c, dots_b.c
print(dots.two.two(), dots_b.d.twenty(), dots.b_c.one(), dots_b.c.ten())
"""
FAILS = {
    "fails/__init__.py": "",
    "fails/hooks.py": """from collections.abc import Callable

from typethon import own

HOOKS: list[Callable[[int], str]] = []


def register(f: own[Callable[[int], str]]) -> None:
    global HOOKS
    HOOKS.append(f)


def run_all(n: int) -> list[str]:
    return [hook(n) for hook in HOOKS]
""",
    "fails/first.py": """import os

import fails.second
from fails.hooks import register

NAMES = ["x" * 40, "y" * 40]
TABLE = {1: "one" * 20}


def handle(n: int) -> str:
    return f"{n} {NAMES} {TABLE}"


register(handle)
LIMIT = int(os.environ["FAILS_LIMIT"])


def limit() -> int:
    return LIMIT
""",
    "fails/second.py": """import fails.first


def total() -> int:
    return sum(len(name) for name in fails.first.NAMES)
""",
    "fails/third.py": "import fails.second\n\nSEEN = fails.second.total()\n\n\ndef seen() -> int:\n    return SEEN\n",
}
FAILS_CALLER = """import os
import fails.hooks
try:
    import fails.first
except KeyError as e:
    print("failed", e)
junk = [bytes(100) for _ in range(5000)]
print(fails.hooks.run_all(1))
try:
    import fails.third
except (AttributeError, KeyError) as e:
    print("failed again")
os.environ["FAILS_LIMIT"] = "3"
import fails.first, fails.third
print(fails.first.limit(), fails.third.seen(), set(fails.hooks.run_all(2)))
"""
FILES = {**EDGES, **NAMES, **ABOVE, **WAITS, **DOTTED, **FAILS}
CALLERS = {
    "edges": EDGES_CALLER,
    "names": NAMES_CALLER,
    "above": ABOVE_CALLER,
    "waits": WAITS_CALLER,
    "behind": BEHIND_CALLER,
    "dots": DOTTED_CALLER,
    "fails": FAILS_CALLER,
}


def built(folder: Path) -> Path:
    listed = ", ".join(f'"src/{name}"' for name in FILES if not name.endswith("__init__.py"))
    sources = {f"src/{name}": text for name, text in FILES.items()}
    write_files(folder / "proj", {"pyproject.toml": PROJECT.replace("LISTED", listed), **sources})
    with pytest.MonkeyPatch.context() as patch:
        patch.chdir(folder / "proj")
        return unpacked(folder)


@pytest.fixture(scope="module")
def site(tmp_path_factory: pytest.TempPathFactory) -> Path:
    return built(tmp_path_factory.mktemp("loading"))


@pytest.mark.parametrize("name", CALLERS)
def test_a_bundle_loads_as_the_files_of_cpython_do(site: Path, name: str) -> None:
    got, want = (run_importing(CALLERS[name], folder) for folder in (site, site.parent / "proj" / "src"))
    assert (want.returncode, want.stderr) == (0, "")
    assert (got.stdout, got.returncode, got.stderr) == (want.stdout, 0, "")


def test_a_failed_import_leaves_the_memory_clean(tmp_path: Path, monkeypatch: pytest.MonkeyPatch) -> None:
    flags = sanitized_flags()
    monkeypatch.setattr(driver, "extension_flags", lambda: flags)
    done = with_sanitizer(FAILS_CALLER, built(tmp_path))
    assert (done.returncode, done.stderr) == (0, "")
    assert done.stdout.startswith("failed 'FAILS_LIMIT'\n")

import subprocess
import sys
from pathlib import Path

import pytest
from support.sanitized_module import sanitized_lines

PACKAGES = Path(__file__).parents[1] / "packages"
MODULES = sorted(PACKAGES.glob("*.py"))
PACKAGE = "".join(p.read_text() for p in sorted(PACKAGES.glob("*/*.py")))
CALLER = f"""{PACKAGE!r}
import sys
sys.path.insert(0, {str(PACKAGES)!r})
import mod, tinypkg

def told(f):
    try:
        f()
    except Exception as e:
        print(type(e), e, e.args, type(e.__cause__), type(e.__context__))

told(mod.main)
"""


def in_python(source: str, caller: str, folder: Path) -> list[str]:
    folder.mkdir()
    (folder / "mod.py").write_text(source)
    done = subprocess.run([sys.executable, "-c", caller], cwd=folder, capture_output=True, text=True, check=False)
    assert not done.returncode, done.stderr
    return done.stdout.splitlines()


@pytest.mark.parametrize("path", MODULES, ids=lambda path: path.stem)
def test_a_module_that_calls_a_package_prints_what_cpython_prints(path: Path, tmp_path: Path) -> None:
    source = path.read_text()
    assert sanitized_lines(source, CALLER, tmp_path / "built") == in_python(source, CALLER, tmp_path / "source")


STRICT = """import tinypkg
import typedpkg


def number() -> int:
    n: int = tinypkg.flag()
    return n


def texts() -> dict[str, str]:
    d: dict[str, str] = tinypkg.table()
    return d


def whole() -> int:
    n: int = tinypkg.add(9223372036854775807)
    return n


def lost() -> int:
    with tinypkg.guard("lost", tinypkg.TinyError):
        n: int = tinypkg.add(1, 2)
        tinypkg.fail("own")
        return n


def absent() -> str:
    s: str = tinypkg.nothing()
    return s


def lied() -> int:
    n: int = typedpkg.lying()
    return n


def kept(n: int) -> int:
    for _ in range(n):
        d: dict[str, int] = tinypkg.table()
        xs = [d["a"], n]
        tinypkg.names(xs, d, tinypkg.box("text"), key=tinypkg.vec(1.5, None)[0])
        try:
            tinypkg.fail("own")
        except tinypkg.TinyError:
            pass
    return n
"""


def test_a_result_is_what_its_annotation_says_or_an_error(tmp_path: Path) -> None:
    calls = "\n".join(f"told(mod.{name})" for name in ("number", "texts", "whole", "lost", "absent", "lied"))
    lines = sanitized_lines(STRICT, f"{CALLER.replace('told(mod.main)', '')}\n{calls}", tmp_path)
    assert [line.partition(" (")[0] for line in lines] == [
        "tinypkg loads",
        "<class 'TypeError'> tinypkg.flag() must be int, not bool; "
        "write int(...) around it, or change the type written for it",
        "<class 'TypeError'> tinypkg.table() value of key 'a' must be str, not int; "
        "write str(...) around it, or change the type written for it",
        "<class 'OverflowError'> int too big to convert",
        "enter lost",
        "exit lost <class 'tinypkg.TinyError'>",
        "<class 'RuntimeError'> the `with` of a Python package hid an exception, "
        "and this function then has no value to return",
        "<class 'TypeError'> tinypkg.nothing() must be str, not NoneType; "
        "change what it returns, or the type written for it",
        "<class 'TypeError'> typedpkg.lying() must be int, not str; "
        "write int(...) around it, or change the type written for it",
    ]


def test_calls_leave_no_object_behind(tmp_path: Path) -> None:
    caller = CALLER.replace("told(mod.main)", "") + (
        "import gc\n"
        "mod.kept(10); gc.collect(); before = sys.getallocatedblocks()\n"
        "mod.kept(500); gc.collect(); print(sys.getallocatedblocks() - before < 50)\n"
    )
    assert sanitized_lines(STRICT, caller, tmp_path)[-1] == "True"


HANDED = """from collections.abc import Callable

import tinypkg


def counter() -> Callable[[], int]:
    seen: list[int] = []

    def up() -> int:
        seen.append(1)
        return len(seen)

    return up


def adder(text: str) -> Callable[[str], str]:
    return lambda more: text + more


def kept(times: int) -> int:
    total = 0
    for _ in range(times):
        up = counter()
        tinypkg.apply(up)
        total += up()
        same: bool = tinypkg.same(up, up)
        total += int(same)
    return total
"""


def test_functions_given_away_are_freed(tmp_path: Path) -> None:
    caller = (
        f"{CALLER.replace('told(mod.main)', '')}\n"
        "import gc\n"
        "def run(n):\n"
        "    mod.kept(n)\n"
        "    for _ in range(n):\n"
        "        add = mod.adder('a'); add.me = add; add('b')\n"
        "    del add; gc.collect()\n"
        "run(10); before = sys.getallocatedblocks()\n"
        "run(500); print(sys.getallocatedblocks() - before < 50, mod.kept(3))\n"
    )
    assert sanitized_lines(HANDED, caller, tmp_path)[-1] == "True 9"


BACK = """from collections.abc import Iterator

import tinypkg

ITEMS: list[int] = [1, 2]
TOTAL: int = 0


def bump(n: int) -> int:
    global ITEMS, TOTAL
    ITEMS.append(n)
    TOTAL += n
    return len(ITEMS)


def held() -> None:
    for x in ITEMS:
        tinypkg.call_back("bump", x)


def walk() -> Iterator[int]:
    yield len(ITEMS)


def kept() -> int:
    n: int = tinypkg.keep_back("walk")
    return n + len(ITEMS)


def free() -> int:
    n: int = tinypkg.call_back("bump", TOTAL)
    return n


def spin() -> int:
    n = 0
    while True:
        n = (n + 1) % 1000
"""


def test_a_value_in_use_is_not_lent_to_a_call_back(tmp_path: Path) -> None:
    calls = "told(mod.held)\nprint(mod.free())\ntold(mod.kept)\nprint(mod.free(), next(mod.walk()))"
    lines = sanitized_lines(BACK, f"{CALLER.replace('told(mod.main)', '')}\n{calls}", tmp_path)
    refused = "<class 'RuntimeError'> Already borrowed ('Already borrowed',) <class 'NoneType'> <class 'NoneType'>"
    assert lines == ["tinypkg loads", refused, "3", refused, "4 4"]


def test_ctrl_c_ends_a_loop_of_a_module(tmp_path: Path) -> None:
    calls = (
        "import signal\n"
        "signal.setitimer(signal.ITIMER_REAL, 0.2)\n"
        "signal.signal(signal.SIGALRM, signal.default_int_handler)\n"
        "try:\n    mod.spin()\nexcept KeyboardInterrupt:\n    print('stopped')\n"
        "print(mod.free())"
    )
    lines = sanitized_lines(BACK, f"{CALLER.replace('told(mod.main)', '')}\n{calls}", tmp_path)
    assert lines == ["tinypkg loads", "stopped", "3"]

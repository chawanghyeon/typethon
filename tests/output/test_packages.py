import subprocess
import sys
from pathlib import Path
from sysconfig import get_path

import pytest
from support.sanitized_module import sanitized_lines
from support.wheels import entered, unpacked

from typethon.diagnostics.errors import CompileError

PACKAGES = Path(__file__).parents[1] / "packages"
MODULES = sorted(PACKAGES.glob("*.py"))
PACKAGE = "".join(p.read_text() for p in sorted(PACKAGES.glob("*pkg/*.py")))
CALLER = f"""{PACKAGE!r}
import sys
sys.path[:0] = [{str(PACKAGES)!r}, {get_path("purelib")!r}]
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
    return in_folder(folder, caller).splitlines()


def in_folder(folder: Path, runs: str) -> str:
    done = subprocess.run([sys.executable, "-c", runs], cwd=folder, capture_output=True, text=True, check=False)
    assert not done.returncode, done.stderr
    return done.stdout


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


def first_kept() -> str:
    s: str = tinypkg.add(1) or "none"
    return s


def first_empty() -> str | None:
    s: str | None = tinypkg.add(0, 0) and "text"
    return s


def kept(n: int) -> int:
    for _ in range(n):
        d: dict[str, int] = tinypkg.table()
        label: str = tinypkg.nothing() or tinypkg.VERSION
        xs = [d["a"], n, len(label)]
        tinypkg.names(xs, d, tinypkg.box("text"), key=tinypkg.vec(1.5, None)[0])
        try:
            tinypkg.fail("own")
        except tinypkg.TinyError:
            pass
    return n
"""


def test_a_result_is_what_its_annotation_says_or_an_error(tmp_path: Path) -> None:
    names = ("number", "texts", "whole", "lost", "absent", "lied", "first_kept", "first_empty")
    calls = "\n".join(f"told(mod.{name})" for name in names)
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
        "<class 'TypeError'> tinypkg.add(1) must be str, not int; "
        "write str(...) around it, or change the type written for it",
        "<class 'TypeError'> tinypkg.add(0, 0) must be str | None, not int; "
        "write str(...) around it, or change the type written for it",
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


EARLY = """from tinypkg import App

app = App("early")


@app.command()
def shown() -> int:
    return later()


app.tried("shown")


def later() -> int:
    return 3


app.tried("shown")
"""


def test_a_decorated_function_called_before_a_later_one_raises_a_name_error(tmp_path: Path) -> None:
    caller = CALLER.replace("told(mod.main)", "")
    lines = sanitized_lines(EARLY, caller, tmp_path / "built")
    assert lines == in_python(EARLY, caller, tmp_path / "source")
    assert lines[2] == "shown NameError: name 'later' is not defined"


TOOL = {
    "names.py": 'KINDS = ["a", "b"]\n\n\ndef kind_text(k: str) -> str:\n    return f"<{k}>"\n',
    "one.py": """import click

from .names import KINDS, kind_text


@click.command("one")
@click.option("--kind", type=click.Choice(KINDS.copy()), default="a")
def one(kind: str) -> None:
    click.echo(kind_text(kind))
""",
    "cli.py": """import click

from .names import kind_text
from .one import one


@click.group()
@click.version_option("3.1")
def cli() -> None:
    print("begins")


@cli.command()
@click.argument("n", type=int)
def two(n: int) -> None:
    print(kind_text(str(n)))


cli.add_command(one)
""",
}
RUNS = """
import tool.cli, tool.one
from click.testing import CliRunner
for line in ("--help", "--version", "one", "one --kind b", "one --kind c", "two 5", "two --help"):
    ended = CliRunner().invoke(tool.cli.cli, line)
    print(ended.exit_code, ended.output)
print(tool.cli.one is tool.one.one, tool.cli.two.callback.__module__, tool.one.one.callback.__module__)
"""


def listed(names: list[str], sources: dict[str, str]) -> dict[str, str]:
    files = {f"tool/{name}": text for name, text in {**sources, "__init__.py": ""}.items()}
    modules = ", ".join(f'"tool/{name}.py"' for name in names)
    build = '[build-system]\nrequires = ["typethon"]\nbuild-backend = "typethon.backend"\n'
    project = '[project]\nname = "tool"\nversion = "1"\n'
    return {**files, "pyproject.toml": f"{project}{build}[tool.typethon]\nmodules = [{modules}]\n"}


NOTED = {
    "options.py": """from typing import Annotated

import typer

KEY = typer.Option("--key", help="The key.")
_SIZE = typer.Option("--size", min=1, help="The size.")
Size = Annotated[int, _SIZE]
""",
    "cli.py": """from typing import Annotated

import typer

from .options import KEY, Size
from .options import KEY as Name

app = typer.Typer(add_completion=False, rich_markup_mode=None)


@app.command()
def show(key: Annotated[str, KEY], size: Size = 1) -> None:
    print("show", key, size)


@app.command()
def hide(key: Annotated[str, Name] = "none") -> None:
    print("hide", key)
""",
}
NOTES = """
import typing
import tool.cli, tool.options
from typer.testing import CliRunner
for line in ("show --help", "show --key a --size 3", "show --key a --size 0", "hide", "hide --key b"):
    ended = CliRunner().invoke(tool.cli.app, line)
    print(ended.exit_code, ended.stdout)
for command in tool.cli.app.registered_commands:
    note = typing.get_type_hints(command.callback, include_extras=True)["key"]
    print(note.__metadata__[0] is tool.options.KEY)
    print(type(command.callback.__annotations__["key"]).__name__)
"""


@pytest.mark.parametrize(
    ("names", "sources", "runs"), [(["names", "one", "cli"], TOOL, RUNS), (["options", "cli"], NOTED, NOTES)]
)
def test_a_command_line_of_several_files_is_the_one_cpython_gives(
    names: list[str], sources: dict[str, str], runs: str, tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    folder = entered(tmp_path, monkeypatch, listed(names, sources))
    assert in_folder(unpacked(tmp_path), runs) == in_folder(folder, runs)


@pytest.mark.parametrize(("names", "sources"), [(["names", "cli"], TOOL), (["cli"], NOTED)])
def test_an_object_that_python_would_have_twice_is_refused(
    names: list[str], sources: dict[str, str], tmp_path: Path, monkeypatch: pytest.MonkeyPatch
) -> None:
    entered(tmp_path, monkeypatch, listed(names, sources))
    with pytest.raises(CompileError, match="this line would run twice"):
        unpacked(tmp_path)


SERVED = """
import asyncio, gc
def call(name, given):
    try:
        print(asyncio.run(mod.mcp.call_tool(name, given)))
    except Exception as e:
        print(type(e), e)
call("count_items", {"name": "apple", "extra": 4})
call("describe", {"names": ["apple", "pear"]})
call("lookup", {"table": ""})
call("lookup", {"table": 3})
print(asyncio.run(mod.mcp.read_resource("schema://tables/x")))
print(asyncio.run(mod.mcp.get_prompt("explain", {"table": "t"})))
"""


def test_a_server_calls_the_functions_it_was_given(tmp_path: Path) -> None:
    source = (PACKAGES / "mcp_tools.py").read_text()
    caller = CALLER.replace("told(mod.main)", SERVED)
    assert sanitized_lines(source, caller, tmp_path / "built") == in_python(source, caller, tmp_path / "source")


DECORATED = """from tinypkg import App

app = App("kept")


@app.command()
def twice(names: list[str]) -> list[str]:
    return [*names, *names]
"""


def test_calls_through_a_decorator_leave_no_object_behind(tmp_path: Path) -> None:
    caller = CALLER.replace("told(mod.main)", "") + (
        "import gc\n"
        "def run(n):\n"
        "    for _ in range(n): mod.app.commands['twice'].f(['a' * n])\n"
        "run(10); gc.collect(); before = sys.getallocatedblocks()\n"
        "run(500); gc.collect(); print(sys.getallocatedblocks() - before < 50)\n"
    )
    assert sanitized_lines(DECORATED, caller, tmp_path)[-1] == "True"

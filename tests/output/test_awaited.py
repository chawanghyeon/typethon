import subprocess
import sys
from pathlib import Path
from sysconfig import get_path

import pytest
from support.sanitized_module import sanitized_lines

PACKAGES = Path(__file__).parents[1] / "packages"

MODULES = sorted((PACKAGES / "awaited").glob("*.py"))
PACKAGE = (PACKAGES / "tinyaio" / "__init__.py").read_text()
START = f"{PACKAGE!r}\nimport sys\nsys.path[:0] = [{str(PACKAGES)!r}, {get_path('purelib')!r}]\n"


def in_python(source: str, caller: str, folder: Path) -> list[str]:
    folder.mkdir()
    (folder / "mod.py").write_text(source)
    done = subprocess.run([sys.executable, "-"], input=caller, cwd=folder, capture_output=True, text=True, check=False)
    assert not done.returncode, done.stderr
    return done.stdout.splitlines()


@pytest.mark.parametrize("path", MODULES, ids=lambda path: path.stem)
def test_an_awaited_function_prints_what_cpython_prints(path: Path, tmp_path: Path) -> None:
    source, caller = path.read_text(), START + path.with_suffix(".caller").read_text()
    assert sanitized_lines(source, caller, tmp_path / "built") == in_python(source, caller, tmp_path / "source")


KEPT = """
import asyncio, gc, mod, tinyaio
async def turns(n):
    for i in range(n):
        await mod.typed(i)
        await mod.chained()
        await mod.caught()
        t = asyncio.create_task(mod.stays())
        await asyncio.sleep(0)
        await asyncio.sleep(0)
        t.cancel()
        await t
        mod.typed(i).close()
        tinyaio.told()
def measured(n):
    asyncio.run(turns(n))
    gc.collect()
    return sys.getallocatedblocks()
measured(5)
before = measured(5)
print(measured(200) - before < 40)
"""


def test_an_awaited_function_leaves_no_object_behind(tmp_path: Path) -> None:
    source = (PACKAGES / "awaited" / "packages.py").read_text()
    assert sanitized_lines(source, START + KEPT, tmp_path / "built") == ["True"]


SLEEPS = """
import asyncio


async def waits(seconds: float) -> str:
    await asyncio.sleep(seconds)
    return "slept"
"""
THREADS = """
import asyncio, mod, threading
loop = asyncio.new_event_loop()
thread = threading.Thread(target=loop.run_forever)
thread.start()
print(asyncio.run_coroutine_threadsafe(mod.waits(0.001), loop).result(5))
async def begin(held):
    c = mod.waits(0.02)
    c.send(None)
    held.append(c)
held = []
for _ in range(2):
    asyncio.run_coroutine_threadsafe(begin(held), loop).result(5)
try:
    held[0].close()
except RuntimeError as e:
    print(e)
held.clear()
print(asyncio.run(mod.waits(0.001)))
print(asyncio.run_coroutine_threadsafe(mod.waits(0.04), loop).result(5))
loop.call_soon_threadsafe(loop.stop)
thread.join()
loop.close()
"""


def test_a_coroutine_ends_on_the_thread_where_it_began(tmp_path: Path) -> None:
    lines = sanitized_lines(SLEEPS, THREADS, tmp_path / "built")
    assert lines == ["slept", "the coroutine began on another thread", "slept", "slept"]


def test_two_loops_of_a_thread_take_turns_when_one_is_idle(tmp_path: Path) -> None:
    caller = """
import asyncio, mod
a, b = asyncio.new_event_loop(), asyncio.new_event_loop()
task = a.create_task(mod.waits(0.02))
a.run_until_complete(asyncio.sleep(0))
for loop in (b, a, b):
    try:
        c = mod.waits(0.001)
        print(loop.run_until_complete(c))
    except RuntimeError as e:
        print(e)
        c.close()
    a.run_until_complete(asyncio.gather(task))
a.close()
b.close()
"""
    lines = sanitized_lines(SLEEPS, caller, tmp_path / "built")
    assert lines == ["the module still works on another event loop of this thread", "slept", "slept"]

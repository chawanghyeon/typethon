import heapq
import multiprocessing
import os
import re
import sys
import time
from collections.abc import Iterable
from dataclasses import dataclass
from pathlib import Path
from types import CodeType

from support.chosen import COVERED, ROOT, TESTS
from support.native import exported, origin_of
from support.reached import reached

from typethon import driver
from typethon.diagnostics.errors import CompileError

SOURCE = str(Path(driver.__file__).parent)
NAMED = re.compile(r"\btt_\w+(?=\()")
WORKERS = 4
FIRST_SECONDS = 0.05


@dataclass
class Run:
    kind: str
    path: Path
    seconds: float
    points: frozenset[int]

    def worth(self, left: set[int]) -> float:
        return len(self.points & left) / max(self.seconds, FIRST_SECONDS)


HIT = set[int]()


if sys.version_info < (3, 14):
    raise SystemExit("run it with CPython 3.14, which reports each branch")
MONITORING, EVENTS = sys.monitoring, sys.monitoring.events


def noted(code: CodeType, *at: int) -> object:
    if code.co_filename.startswith(SOURCE):
        HIT.add(hash((code.co_filename, code.co_qualname, at)))
    return MONITORING.DISABLE


def watch() -> None:
    MONITORING.use_tool_id(MONITORING.COVERAGE_ID, "coverage")
    for event in (EVENTS.LINE, EVENTS.BRANCH_LEFT, EVENTS.BRANCH_RIGHT):
        MONITORING.register_callback(MONITORING.COVERAGE_ID, event, noted)
    MONITORING.set_events(MONITORING.COVERAGE_ID, EVENTS.LINE | EVENTS.BRANCH_LEFT | EVENTS.BRANCH_RIGHT)


def compiled(kind: str, path: Path) -> str:
    source = path.read_text()
    if kind == "program":
        return driver.to_c(source, origin_of(path)).text
    if kind == "module":
        return driver.extension_code(exported(path), "mod")[0].text
    (driver.check_module if path.stem.startswith("module_") else driver.check)(source)
    return ""


def measured(given: tuple[str, Path]) -> Run:
    HIT.clear()
    MONITORING.restart_events()
    began, code = time.process_time(), ""
    try:
        code = compiled(*given)
    except (CompileError, SyntaxError):
        pass
    seconds = time.process_time() - began
    return Run(*given, seconds, frozenset(HIT | {hash(name) for name in NAMED.findall(reached(code))}))


def fewest(runs: Iterable[Run]) -> set[tuple[str, Path]]:
    known = list(runs)
    left = set[int]().union(*(run.points for run in known))
    waiting = [(-run.worth(left), i) for i, run in enumerate(known)]
    heapq.heapify(waiting)
    kept = set[tuple[str, Path]]()
    while left:
        run = known[(i := heapq.heappop(waiting)[1])]
        worth = -run.worth(left)
        if waiting and worth > waiting[0][0]:
            heapq.heappush(waiting, (worth, i))
            continue
        kept.add((run.kind, run.path))
        left -= run.points
    return kept


def main() -> None:
    programs = sorted((TESTS / "run").glob("*/*.py"))
    given = [(kind, path) for kind in ("program", "module") for path in programs]
    given += [("ui", path) for path in sorted((TESTS / "ui").glob("*/*.py"))]
    os.environ["PYTHONHASHSEED"] = "0"
    spawning = multiprocessing.get_context("spawn")
    with spawning.Pool(WORKERS, watch) as pool:
        runs = pool.map(measured, given, chunksize=8)
    kept = fewest(runs)
    left_out = [run for run in runs if (run.kind, run.path) not in kept]
    COVERED.write_text("".join(f"{run.kind} {run.path.relative_to(ROOT)}\n" for run in left_out))
    seconds = sum(run.seconds for run in runs)
    apart = sum(run.seconds for run in left_out)
    print(
        f"{len(kept)} of {len(runs)} runs reach all, in {seconds - apart:.0f} of {seconds:.0f} seconds of the compiler"
    )


if __name__ == "__main__":
    main()

from dataclasses import dataclass, field
from pathlib import Path

import pytest
from support.native import expected_file, origin_of

from typethon import driver
from typethon.diagnostics.errors import CompileError, Diagnostics, render_text
from typethon.middle.modes import Modes
from typethon.middle.program import INIT, Func, Program
from typethon.resolve.project import Joined, Project
from typethon.typeck import check
from typethon.typeck.state import FnCtxt

UI = Path(__file__).parents[1] / "ui"
CASES = sorted([*UI.glob("*/*.py"), *UI.glob("projects/*/main.py")])


@dataclass
class Runs:
    modes: list[Modes] = field(default_factory=list)
    front_ends: int = 0
    woven: bool = False


@pytest.fixture
def runs(monkeypatch: pytest.MonkeyPatch) -> Runs:
    counted, stages, front_end = Runs(), driver.stages, driver.front_end

    def staged(joined: Joined, errors: Diagnostics, executable: bool, modes: Modes) -> Program:
        counted.modes.append(modes)
        try:
            return stages(joined, errors, executable, modes)
        finally:
            counted.woven = counted.woven or errors.woven

    def entered(project: Project, errors: Diagnostics, modes: Modes | None = None) -> Program:
        counted.front_ends += 1
        return front_end(project, errors, modes)

    monkeypatch.setattr(driver, "stages", staged)
    monkeypatch.setattr(driver, "front_end", entered)
    return counted


@pytest.fixture
def last_body_first(monkeypatch: pytest.MonkeyPatch) -> None:
    in_order = check.check_all

    def backward(cx: FnCtxt, pending: list[Func]) -> None:
        first = [f for f in pending if f.name == INIT]
        in_order(cx, [*first, *reversed(pending[len(first) :])])

    monkeypatch.setattr(check, "check_all", backward)


@pytest.mark.usefixtures("last_body_first")
@pytest.mark.parametrize("path", CASES, ids=lambda p: f"{p.parent.name}-{p.stem}")
def test_each_stage_runs_once_and_the_order_of_the_bodies_changes_no_error(path: Path, runs: Runs) -> None:
    checked = driver.check_module if path.stem.startswith("module_") else driver.check
    with pytest.raises(CompileError) as raised:
        checked(path.read_text(), origin_of(path) if path.name == "main.py" else None)
    if path.name != "main.py":
        assert render_text(raised.value.diagnostics, path.read_text(), path.name) == expected_file(path).read_text()
    assert runs.woven or len(runs.modes) <= runs.front_ends
    assert runs.front_ends == 1 or runs.modes[0].size

from dataclasses import dataclass
from pathlib import Path

import pytest
from support.chosen import distinct
from support.native import expected_file, origin_of

from typethon import driver
from typethon.diagnostics.errors import CompileError, Diagnostics
from typethon.diagnostics.printed import render_text
from typethon.middle.function_names import INIT
from typethon.middle.program import Func, Program
from typethon.mir import check_bodies
from typethon.mir.body import Body
from typethon.mir.check_bodies import BodyForm
from typethon.mir.summaries import Summaries
from typethon.resolve.project import Joined, Project
from typethon.typeck import check
from typethon.typeck.state import FnCtxt

UI = Path(__file__).parents[1] / "ui"
CASES = distinct("ui", sorted([*UI.glob("*/*.py"), *UI.glob("projects/*/main.py")]))


@dataclass
class Runs:
    stages: int = 0
    front_ends: int = 0
    borrow_checks: int = 0
    passes: int = 0
    woven: bool = False


@pytest.fixture
def runs(monkeypatch: pytest.MonkeyPatch) -> Runs:
    counted, stages, front_end, check_borrows = Runs(), driver.stages, driver.front_end, driver.check_borrows
    check_forms = check_bodies.check_forms

    def staged(joined: Joined, errors: Diagnostics, project: Project) -> Program:
        counted.stages += 1
        try:
            return stages(joined, errors, project)
        finally:
            counted.woven = counted.woven or errors.woven

    def entered(project: Project, errors: Diagnostics) -> Program:
        counted.front_ends += 1
        return front_end(project, errors)

    def borrow_checked(bodies: list[Body], prog: Program, errors: Diagnostics) -> Summaries:
        counted.borrow_checks += 1
        return check_borrows(bodies, prog, errors)

    def passed(forms: list[BodyForm], summaries: Summaries, prog: Program, errors: Diagnostics) -> None:
        counted.passes += 1
        check_forms(forms, summaries, prog, errors)

    monkeypatch.setattr(check_bodies, "check_forms", passed)
    monkeypatch.setattr(driver, "stages", staged)
    monkeypatch.setattr(driver, "front_end", entered)
    monkeypatch.setattr(driver, "check_borrows", borrow_checked)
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
    assert runs.front_ends == 1
    assert runs.woven or runs.stages <= 1
    assert runs.borrow_checks <= 1
    assert runs.passes <= 1

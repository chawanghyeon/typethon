from dataclasses import dataclass, field
from pathlib import Path

import pytest
from support.native import origin_of

from typethon import driver
from typethon.diagnostics.errors import CompileError, Diagnostics
from typethon.middle.modes import Modes
from typethon.middle.program import Program
from typethon.resolve.project import Joined, Project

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


@pytest.mark.parametrize("path", CASES, ids=lambda p: f"{p.parent.name}-{p.stem}")
def test_each_stage_runs_once_for_a_rejected_program(path: Path, runs: Runs) -> None:
    check = driver.check_module if path.stem.startswith("module_") else driver.check
    with pytest.raises(CompileError):
        check(path.read_text(), origin_of(path) if path.name == "main.py" else None)
    assert runs.woven or len(runs.modes) <= runs.front_ends
    assert runs.front_ends == 1 or runs.modes[0].size

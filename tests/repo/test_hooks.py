import os
import subprocess
from pathlib import Path

import pytest

ROOT = Path(__file__).parents[2]
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, env=ENV, check=True, capture_output=True)


def exported(repo: Path, folder: Path, *commit: str) -> list[str]:
    subprocess.run([str(ROOT / "scripts" / "export-index"), str(folder), *commit], cwd=repo, env=ENV, check=True)
    return sorted(p.name for p in folder.iterdir())


@pytest.fixture
def repo(tmp_path: Path) -> Path:
    made = tmp_path / "repo"
    made.mkdir()
    git(made, "init", "-q")
    return made


def test_a_commit_is_exported_without_what_is_staged_after_it(repo: Path, tmp_path: Path) -> None:
    (repo / "kept.py").write_text("committed\n")
    git(repo, "add", "kept.py")
    git(repo, "-c", "user.name=a", "-c", "user.email=a@example.com", "commit", "-q", "--no-gpg-sign", "-m", "one")
    (repo / "kept.py").write_text("staged\n")
    git(repo, "add", "kept.py")
    assert exported(repo, tmp_path / "commit", "HEAD") == ["kept.py"]
    assert (tmp_path / "commit" / "kept.py").read_text() == "committed\n"


def test_the_commit_check_runs_on_the_staged_files_alone(repo: Path, tmp_path: Path) -> None:
    (repo / "kept.py").write_text("staged\n")
    git(repo, "add", "kept.py")
    (repo / "kept.py").write_text("unstaged\n")
    (repo / "loose.py").write_text("untracked\n")
    staged = tmp_path / "staged"
    (staged / ".venv").mkdir(parents=True)
    (staged / "stale.py").write_text("from the commit before\n")
    assert exported(repo, staged) == [".venv", "kept.py"]
    assert (staged / "kept.py").read_text() == "staged\n"

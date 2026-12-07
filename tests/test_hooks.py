import os
import subprocess
from pathlib import Path

ROOT = Path(__file__).parent.parent
ENV = {k: v for k, v in os.environ.items() if not k.startswith("GIT_")}


def git(repo: Path, *args: str) -> None:
    subprocess.run(["git", *args], cwd=repo, env=ENV, check=True, capture_output=True)


def test_the_commit_check_runs_on_the_staged_files_alone(tmp_path: Path) -> None:
    repo = tmp_path / "repo"
    repo.mkdir()
    git(repo, "init", "-q")
    (repo / "kept.py").write_text("staged\n")
    git(repo, "add", "kept.py")
    (repo / "kept.py").write_text("unstaged\n")
    (repo / "loose.py").write_text("untracked\n")
    staged = tmp_path / "staged"
    (staged / ".venv").mkdir(parents=True)
    (staged / "stale.py").write_text("from the commit before\n")
    subprocess.run([str(ROOT / "scripts" / "export-index"), str(staged)], cwd=repo, env=ENV, check=True)
    assert sorted(p.name for p in staged.iterdir()) == [".venv", "kept.py"]
    assert (staged / "kept.py").read_text() == "staged\n"

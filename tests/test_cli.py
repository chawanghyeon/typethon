from pathlib import Path

import pytest

from typethon.cli import main


def test_check_reports_syntax_error_with_line(tmp_path: Path, capsys: pytest.CaptureFixture[str]) -> None:
    source = tmp_path / "bad.py"
    source.write_text("def main() -> None:\n    x = (\n")
    assert main(["check", str(source)]) == 1
    assert f"{source}:2:" in capsys.readouterr().err


def test_check_accepts_valid_source(tmp_path: Path) -> None:
    source = tmp_path / "ok.py"
    source.write_text("def main() -> None:\n    pass\n")
    assert main(["check", str(source)]) == 0

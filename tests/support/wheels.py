import zipfile
from pathlib import Path

import pytest
from support.native import write_files

from typethon import backend


def entered(tmp_path: Path, monkeypatch: pytest.MonkeyPatch, files: dict[str, str]) -> Path:
    root = tmp_path / "proj"
    write_files(root, files)
    monkeypatch.chdir(root)
    return root


def unpacked(tmp_path: Path) -> Path:
    name = backend.build_wheel(str(tmp_path / "dist"))
    with zipfile.ZipFile(tmp_path / "dist" / name) as wheel:
        wheel.extractall(tmp_path / "site")
    return tmp_path / "site"

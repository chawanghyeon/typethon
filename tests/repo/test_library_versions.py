import re
import tomllib
from pathlib import Path

ROOT = Path(__file__).parents[2]
ROW = re.compile(r"^\| `([a-z-]+)` \| ([0-9.]+) \|$", re.MULTILINE)


def test_the_reference_names_the_versions_the_tests_compare_with() -> None:
    locked = {p["name"]: p["version"] for p in tomllib.loads((ROOT / "uv.lock").read_text())["package"]}
    written = dict(ROW.findall((ROOT / "docs" / "reference" / "language.md").read_text()))
    assert "fastapi" in written
    assert written == {name: locked[name] for name in written}

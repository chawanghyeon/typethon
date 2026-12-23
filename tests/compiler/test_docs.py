import re
from pathlib import Path

import pytest
from support.native import diagnostics, runs_as_cpython

ROOT = Path(__file__).parents[2]
PAGES = [ROOT / "docs" / "reference" / "language.md", *sorted((ROOT / "skills" / "typethon").rglob("*.md"))]
FENCE = re.compile(r"^```python\b", re.MULTILINE)
BLOCK = re.compile(r"^```python(?: reject=([a-z-]+))?\n(.*?)^```$", re.MULTILINE | re.DOTALL)
MAIN = 'if __name__ == "__main__":'
SERVER = "FastAPI("


def place(page: Path, text: str, start: int) -> str:
    line = text.count("\n", 0, start) + 1
    return f"{page.relative_to(ROOT)}:{line}"


def found(source: str) -> list[str]:
    return diagnostics(source, module=MAIN not in source and SERVER not in source)


def blocks(page: Path) -> list[tuple[str, str, str]]:
    text = page.read_text()
    return [(place(page, text, m.start()), m[1] or "", m[2]) for m in BLOCK.finditer(text)]


BLOCKS = [block for page in PAGES for block in blocks(page)]
REJECTED = [(at, code, source) for at, code, source in BLOCKS if code]
ACCEPTED = [(at, source) for at, code, source in BLOCKS if not code]


@pytest.mark.parametrize("page", PAGES, ids=lambda p: str(p.relative_to(ROOT)))
def test_every_python_block_of_a_page_is_read(page: Path) -> None:
    assert len(blocks(page)) == len(FENCE.findall(page.read_text()))


@pytest.mark.parametrize(("code", "source"), [b[1:] for b in REJECTED], ids=[b[0] for b in REJECTED])
def test_a_rejected_block_gives_its_code(code: str, source: str) -> None:
    assert found(source) == [code]


@pytest.mark.parametrize("source", [b[1] for b in ACCEPTED], ids=[b[0] for b in ACCEPTED])
def test_an_accepted_block_compiles_and_prints_what_cpython_prints(source: str, tmp_path: Path) -> None:
    assert found(source) == []
    if MAIN in source:
        assert runs_as_cpython(source, tmp_path) == 0

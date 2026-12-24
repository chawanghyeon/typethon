import re
from pathlib import Path

import pytest
from support.native import diagnostics

from typethon import driver
from typethon.diagnostics.codes import Code, explanation
from typethon.validate.imports import provided_modules

ROOT = Path(__file__).parents[2]
SOURCE = "\n".join(p.read_text() for p in (ROOT / "src" / "typethon").rglob("*.py") if p.name != "codes.py")
HEADER = re.compile(r"^error\[([a-z-]+)\]", re.MULTILINE)
SHOWN = {m for p in (ROOT / "tests" / "ui").glob("*/*.err") for m in HEADER.findall(p.read_text())}


@pytest.mark.parametrize("code", list(Code), ids=str)
def test_every_code_is_raised_somewhere(code: Code) -> None:
    assert f"Code.{code.name}" in SOURCE


@pytest.mark.parametrize("code", list(Code), ids=str)
def test_every_code_has_a_ui_case(code: Code) -> None:
    assert str(code) in SHOWN


def test_the_explain_folder_holds_one_explanation_per_code() -> None:
    folder = ROOT / "src" / "typethon" / "diagnostics" / "explain"
    assert sorted(p.name for p in folder.iterdir()) == sorted(f"{code}.md" for code in Code)


def test_every_ui_case_names_a_known_code() -> None:
    assert SHOWN <= set(map(str, Code))


EXAMPLE = re.compile(r"^## (Rejected|Accepted)\n\n```python( module)?\n(.*?)^```$", re.MULTILINE | re.DOTALL)


def examples(code: Code) -> list[tuple[str, bool, str]]:
    return [(kind, bool(module), source) for kind, module, source in EXAMPLE.findall(explanation(code))]


@pytest.mark.parametrize("code", list(Code), ids=str)
def test_every_code_is_explained_with_a_rejected_and_an_accepted_example(code: Code) -> None:
    assert explanation(code).startswith(f"# {code}\n\n")
    assert sorted(kind for kind, _, _ in examples(code)) == ["Accepted", "Rejected"]


@pytest.mark.parametrize("code", list(Code), ids=str)
def test_the_rejected_example_gives_its_code_and_the_accepted_one_compiles(code: Code) -> None:
    found = {kind: diagnostics(source, module) for kind, module, source in examples(code)}
    assert found == {"Rejected": [str(code)], "Accepted": []}


def test_the_page_of_unresolved_import_lists_every_module(bless: bool) -> None:
    path = ROOT / "src" / "typethon" / "diagnostics" / "explain" / "unresolved-import.md"
    listed = ", ".join(f"`{m}`" for m in sorted(provided_modules(driver.LIBRARIES)))
    page = path.read_text()
    given = re.sub(r"The modules it has: .*", f"The modules it has: {listed}.", page)
    if bless:
        path.write_text(given)
    assert bless or page == given

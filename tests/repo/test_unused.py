import ast
import re
from collections import Counter
from collections.abc import Iterator
from functools import cache
from pathlib import Path

ROOT = Path(__file__).parents[2]
SOURCE = ROOT / "src" / "typethon"
WORD = re.compile(r"[A-Za-z_]\w*")
BUILD_HOOKS = ("build_wheel", "build_sdist", "build_editable")
VISITED = re.compile(r"visit_\w+|generic_visit|__\w+__")


@cache
def modules() -> dict[Path, ast.Module]:
    written = [p for p in sorted(SOURCE.rglob("*.py")) if p.name != "definitions.py"]
    return {path: ast.parse(path.read_text()) for path in written}


def words(node: ast.AST) -> Iterator[str]:
    match node:
        case ast.Name(id=name, ctx=ast.Load()) | ast.Attribute(attr=name):
            yield name
        case ast.keyword(arg=str(name)):
            yield name
        case ast.Constant(value=str(text)):
            yield from WORD.findall(text)


def looked_up(node: ast.AST) -> Iterator[str]:
    match node:
        case (
            ast.Call(func=ast.Name(id="getattr"), args=[_, ast.JoinedStr(values=parts), *_])
            | ast.Call(func=ast.Name(id="Intrinsic"), args=[ast.JoinedStr(values=parts)])
        ):
            yield "".join(re.escape(str(p.value)) if isinstance(p, ast.Constant) else r"\w+" for p in parts)


def used() -> tuple[Counter[str], re.Pattern[str]]:
    nodes = [node for tree in modules().values() for node in ast.walk(tree)]
    patterns = {pattern for node in nodes for pattern in looked_up(node)}
    return Counter(word for node in nodes for word in words(node)), re.compile("|".join(sorted(patterns)))


def names_of(node: ast.stmt) -> list[str]:
    match node:
        case ast.FunctionDef(name=name) | ast.AsyncFunctionDef(name=name) | ast.ClassDef(name=name):
            return [name]
        case ast.Assign(targets=targets):
            return [t.id for t in targets if isinstance(t, ast.Name)]
        case ast.AnnAssign(target=ast.Name(id=name)):
            return [name]
    return []


def defined(body: list[ast.stmt]) -> Iterator[tuple[int, str, str]]:
    for node in body:
        value = node.value.value if isinstance(node, ast.Assign) and isinstance(node.value, ast.Constant) else ""
        yield from ((node.lineno, name, str(value)) for name in names_of(node))
        if isinstance(node, ast.ClassDef):
            yield from defined(node.body)


def test_every_name_the_compiler_defines_is_used() -> None:
    names, patterns = used()
    unused = [
        f"{path.relative_to(ROOT)}:{line} {name}"
        for path, tree in modules().items()
        for line, name, value in defined(tree.body)
        if name not in names and names[value] < 2 and name not in BUILD_HOOKS
        if not any(p.fullmatch(text) for p in (VISITED, patterns) for text in (name, value))
    ]
    assert unused == []

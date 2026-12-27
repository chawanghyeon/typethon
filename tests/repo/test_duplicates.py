import ast
import re
from collections import defaultdict
from pathlib import Path

from typethon.middle.library import DEFINITIONS_FILE
from typethon.middle.program import Bindings
from typethon.resolve.resolve import local_names
from typethon.syntax.statements import is_block
from typethon.syntax.walk import copied, walk

ROOT = Path(__file__).parents[2]
PACKAGE = ROOT / "src" / "typethon"
TESTS = [p for p in (ROOT / "tests").glob("*/*.py") if p.parent.name not in ("packages", "run", "ui", "web")]
MODULES = sorted(p for p in PACKAGE.rglob("*.py") if p.name != DEFINITIONS_FILE)
SOURCES = sorted([*MODULES, *TESTS, ROOT / "bench" / "run.py"])
MIN_NODES = 20
MIN_C_LINE = 40
WINDOWS = (1, 2, 3)


def without_annotations(tree: ast.Module) -> ast.Module:
    for node in walk(tree):
        if isinstance(node, ast.AnnAssign | ast.arg):
            node.annotation = ast.Constant(None)
        if isinstance(node, ast.FunctionDef | ast.ClassDef):
            node.decorator_list = []
        if isinstance(node, ast.FunctionDef):
            node.returns = None
    return tree


def shape(nodes: list[ast.stmt], local: set[str]) -> str:
    tree = ast.Module([copied(n) for n in nodes], [])
    renamed: dict[str, str] = {}
    for node in Bindings().names_in([tree], local):
        node.id = renamed.setdefault(node.id, f"v{len(renamed)}")
    return ast.dump(tree)


def size(nodes: list[ast.stmt]) -> int:
    return sum(1 for n in nodes for _ in walk(n))


def fragments(func: ast.FunctionDef) -> list[list[ast.stmt]]:
    out: list[list[ast.stmt]] = []
    for node in walk(func):
        if isinstance(node, ast.expr):
            out.append([ast.copy_location(ast.Expr(node), node)])
        for body in (getattr(node, "body", None), getattr(node, "orelse", None)):
            if is_block(body):
                out += [body[i : i + k] for k in WINDOWS for i in range(len(body) - k + 1)]
    return out


def clones() -> list[list[str]]:
    seen: dict[str, set[str]] = defaultdict(set)
    for path in SOURCES:
        tree = without_annotations(ast.parse(path.read_text()))
        for func in (n for n in walk(tree) if isinstance(n, ast.FunctionDef)):
            local = local_names(func)
            for part in fragments(func):
                if size(part) >= MIN_NODES:
                    seen[shape(part, local)].add(f"{path.relative_to(ROOT)}:{part[0].lineno}")
    return sorted(sorted(places) for places in seen.values() if len(places) > 1)


def test_no_code_is_written_twice() -> None:
    assert clones() == []


def runtime_lines() -> list[str]:
    texts = [path.read_text() for path in sorted((PACKAGE / "runtime").rglob("*.h"))]
    lines = [line.strip() for text in texts for line in text.splitlines()]
    return [line for line in lines if len(line) >= MIN_C_LINE]


def test_no_runtime_line_is_written_twice() -> None:
    counts: dict[str, int] = defaultdict(int)
    for line in runtime_lines():
        counts[line] += 1
    assert sorted(line for line, n in counts.items() if n > 1) == []


def string_texts(tree: ast.Module) -> list[tuple[str, int]]:
    parts = {id(v) for n in walk(tree) if isinstance(n, ast.JoinedStr) for v in n.values}
    texts: list[tuple[str, int]] = []
    for node in walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and id(node) not in parts:
            texts.append((node.value, node.lineno))
        if isinstance(node, ast.JoinedStr):
            text = "".join(str(v.value) if isinstance(v, ast.Constant) else "@" for v in node.values)
            texts.append((text, node.lineno))
    return texts


def test_no_generated_c_or_message_is_written_twice() -> None:
    seen: dict[str, set[str]] = defaultdict(set)
    for path in MODULES:
        for text, line in string_texts(ast.parse(path.read_text())):
            for piece in re.split(r"[;{}]", text):
                if len(piece.strip()) >= MIN_C_LINE:
                    seen[piece.strip()].add(f"{path.relative_to(PACKAGE)}:{line}")
    runtime = set(runtime_lines())
    assert sorted(sorted(places) for piece, places in seen.items() if len(places) > 1 or piece in runtime) == []

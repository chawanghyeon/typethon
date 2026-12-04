import ast
import copy
from collections import defaultdict
from pathlib import Path

from typethon.resolve import names_in

ROOT = Path(__file__).parent.parent
PACKAGE = ROOT / "src" / "typethon"
SOURCES = sorted([*PACKAGE.glob("*.py"), *(ROOT / "tests").glob("*.py"), ROOT / "bench" / "run.py"])
MIN_NODES = 20
MIN_C_LINE = 40
WINDOWS = (1, 2, 3)


def without_annotations(tree: ast.Module) -> ast.Module:
    for node in ast.walk(tree):
        if isinstance(node, ast.AnnAssign | ast.arg):
            node.annotation = ast.Constant(None)
        if isinstance(node, ast.FunctionDef | ast.ClassDef):
            node.decorator_list = []
        if isinstance(node, ast.FunctionDef):
            node.returns = None
    return tree


def local_names(func: ast.FunctionDef) -> set[str]:
    names = {a.arg for a in ast.walk(func.args) if isinstance(a, ast.arg)}
    names |= {n.id for n in ast.walk(func) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)}
    return names


def shape(nodes: list[ast.stmt], local: set[str]) -> str:
    tree = ast.Module([copy.deepcopy(n) for n in nodes], [])
    renamed: dict[str, str] = {}
    for node in names_in([tree], local):
        node.id = renamed.setdefault(node.id, f"v{len(renamed)}")
    return ast.dump(tree)


def size(nodes: list[ast.stmt]) -> int:
    return sum(1 for n in nodes for _ in ast.walk(n))


def fragments(func: ast.FunctionDef) -> list[list[ast.stmt]]:
    out: list[list[ast.stmt]] = []
    for node in ast.walk(func):
        if isinstance(node, ast.expr):
            out.append([ast.copy_location(ast.Expr(node), node)])
        for body in (getattr(node, "body", None), getattr(node, "orelse", None)):
            if isinstance(body, list) and body and isinstance(body[0], ast.stmt):
                out += [body[i : i + k] for k in WINDOWS for i in range(len(body) - k + 1)]
    return out


def clones() -> list[list[str]]:
    seen: dict[str, set[str]] = defaultdict(set)
    for path in SOURCES:
        tree = without_annotations(ast.parse(path.read_text()))
        for func in (n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef)):
            local = local_names(func)
            for part in fragments(func):
                if size(part) >= MIN_NODES:
                    seen[shape(part, local)].add(f"{path.relative_to(ROOT)}:{part[0].lineno}")
    return sorted(sorted(places) for places in seen.values() if len(places) > 1)


def test_no_code_is_written_twice() -> None:
    assert clones() == []


def test_no_runtime_line_is_written_twice() -> None:
    lines = [line.strip() for line in (PACKAGE / "runtime.h").read_text().splitlines()]
    counts: dict[str, int] = defaultdict(int)
    for line in lines:
        if len(line) >= MIN_C_LINE:
            counts[line] += 1
    assert sorted(line for line, n in counts.items() if n > 1) == []

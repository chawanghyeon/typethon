import ast
import asyncio
import builtins
import importlib
import random
import re
import sys
from collections.abc import Iterator
from functools import cache
from pathlib import Path

import pytest

from typethon import driver
from typethon.diagnostics.errors import CompileError, Diagnostic

ROOT = Path(__file__).parents[2]
PROGRAMS = sorted((ROOT / "tests" / "run").glob("*/*.py"))
GROUPS = 24
EACH = 3
DEEP = 20_000
WRONG = ("None", "2.5", "'zz'", "b'zz'", "7", "[1.5]", "lambda q: q", "{'k': None}")
SHOWN_BY = (
    "typing",
    "collections.abc",
    "asyncio",
    "warnings",
    "time",
    "subprocess",
    "re",
    "fractions",
    "_csv",
    "ipaddress",
    "tarfile",
    "http.client",
    "urllib.parse",
    "pwdlib.hashers.bcrypt",
    "sqlite3",
    "ssl",
)
DEFINED = re.compile(r"^\s*(?:async def|def|class) ([A-Za-z_]\w*)", re.MULTILINE)
WORD = re.compile(r"[$A-Za-z_][\w$]*")
OFFERED = re.compile(r"\b(?:it has|provides) .*")


def source_texts(path: Path) -> Iterator[str]:
    text = path.read_text()
    if path.name == "definitions.py":
        yield text
    for node in ast.walk(ast.parse(text)):
        if isinstance(node, ast.JoinedStr):
            yield "".join(part.value if isinstance(part, ast.Constant) else "x" for part in node.values)  # type: ignore
        elif isinstance(node, ast.Constant) and isinstance(node.value, str):
            yield node.value


@cache
def library_names() -> frozenset[str]:
    files = (ROOT / "src" / "typethon" / "libraries").rglob("*.py")
    return frozenset(name for path in files for text in source_texts(path) for name in DEFINED.findall(text))


@cache
def public_names() -> frozenset[str]:
    modules = [importlib.import_module(name) for name in SHOWN_BY]
    return frozenset(name for module in (builtins, asyncio.AbstractEventLoop, *modules) for name in dir(module))


def inner_name(word: str, source: str) -> bool:
    if word in source or (word.startswith("__") and word.endswith("__")):
        return False
    made = word in library_names() and (word[0].isupper() or "_" in word)
    return "$" in word or word.startswith("_") or (made and word not in public_names())


def said(d: Diagnostic) -> Iterator[str]:
    yield from (d.message, *(note.message for note in d.notes))
    if d.fix is not None:
        yield from (d.fix.message, *(edit.content for edit in d.fix.edits))


def nodes_of(tree: ast.AST, kind: type[ast.AST]) -> list[ast.AST]:
    return [node for node in ast.walk(tree) if isinstance(node, kind)]


def written(tree: ast.AST) -> str:
    limit = sys.getrecursionlimit()
    sys.setrecursionlimit(DEEP)
    try:
        return ast.unparse(tree)
    finally:
        sys.setrecursionlimit(limit)


def other_argument(source: str, chance: random.Random) -> str:
    tree = ast.parse(source)
    calls = nodes_of(tree, ast.Call)
    if not calls:
        return source
    call = chance.choice(calls)
    assert isinstance(call, ast.Call)
    wrong = ast.parse(chance.choice(WRONG), mode="eval").body
    kind = chance.randrange(4)
    if kind == 0 and call.args:
        call.args.pop()
    elif kind == 1:
        call.args.append(wrong)
    elif call.args:
        call.args[chance.randrange(len(call.args))] = wrong
    else:
        call.keywords.append(ast.keyword("nope", wrong))
    return written(tree)


def other_attribute(source: str, chance: random.Random) -> str:
    tree = ast.parse(source)
    read = [n for n in nodes_of(tree, ast.Attribute) if isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Load)]
    if read:
        chance.choice(read).attr = "nope"
    return written(tree)


def other_use(source: str, chance: random.Random) -> str:
    tree = ast.parse(source)
    calls = nodes_of(tree, ast.Expr) + nodes_of(tree, ast.Assign)
    used = [s for s in calls if isinstance(s, ast.Expr | ast.Assign) and isinstance(s.value, ast.Call)]
    if used:
        statement = chance.choice(used)
        added = chance.choice(("({}) + None", "({}).nope()", "[({}), None][0].nope"))
        statement.value = ast.parse(added.format(ast.unparse(statement.value)), mode="eval").body
    return written(tree)


def inner_names(source: str) -> list[tuple[str, str]]:
    try:
        driver.check(source)
    except CompileError as e:
        texts = [OFFERED.sub("", text) for d in e.diagnostics for text in said(d)]
        return [(word, text) for text in texts for word in WORD.findall(text) if inner_name(word, source)]
    return []


@pytest.mark.parametrize("group", range(GROUPS))
def test_the_error_of_a_broken_library_use_shows_only_names_of_the_program(group: int) -> None:
    found = []
    for path in PROGRAMS[group :: GROUPS * EACH]:
        source = path.read_text()
        for change in (other_argument, other_attribute, other_use):
            broken = change(source, random.Random(path.name))
            found += [(path.name, change.__name__, *shown) for shown in inner_names(broken)]
    assert found == []

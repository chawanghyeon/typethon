import ast
from dataclasses import dataclass
from itertools import pairwise

from typethon.diagnostics.errors import (
    INNER_LINE,
    NEXT_LINE,
    Applicability,
    Fix,
    deleted_lines,
    help_only,
    replaced,
)
from typethon.libraries.collections.forms import MODULE, CollectionsForms
from typethon.middle.library import Library, Picked, Refusal, Variant, defined_in, internal_name
from typethon.syntax.astutil import placed, tree_text
from typethon.syntax.calls import called_name, calls_within
from typethon.syntax.comprehensions import items_written
from typethon.syntax.expressions import is_none, literal_type_name, string_literal
from typethon.syntax.statements import assigned_name

CONVERTED = ("bool", "float", "int", "str")
NAMEDTUPLE = (
    "`collections.namedtuple` is a function that makes a class from field names, and typethon needs the type of "
    "each field; write `class Point(NamedTuple)` with `from typing import NamedTuple`"
)


def gives_items(call: ast.Call) -> bool:
    call.args = [items_written(a) for a in call.args]
    first = call.args[0] if call.args else None
    if isinstance(first, ast.List) and not first.elts:
        call.keywords += [placed(ast.keyword("maxlen", limit), limit) for limit in call.args[1:]]
        call.args = []
    return bool(call.args)


def field_names(fields: ast.expr) -> list[str] | None:
    text = string_literal(fields)
    if text is not None:
        return text.replace(",", " ").split()
    if not isinstance(fields, ast.List | ast.Tuple):
        return None
    found = [string_literal(e) for e in fields.elts]
    return [f for f in found if f is not None] if None not in found else None


@dataclass(frozen=True)
class Tupled:
    name: str
    fields: dict[str, str | None]

    @property
    def text(self) -> str:
        return INNER_LINE.join([f"class {self.name}(NamedTuple):", *(f"{n}: {t}" for n, t in self.fields.items())])

    @property
    def unknown(self) -> list[str]:
        return [f"`{n}` of `{self.name}`" for n, t in self.fields.items() if t is None]


def value_type(e: ast.expr) -> str | None:
    if isinstance(e, ast.JoinedStr):
        return "str"
    if isinstance(e, ast.UnaryOp):
        return None if isinstance(e.op, ast.Not) else value_type(e.operand)
    made = called_name(e)
    return made if made in CONVERTED else literal_type_name(e)


def field_type(calls: list[ast.Call], place: int, name: str) -> str | None:
    keywords = [k for c in calls for k in c.keywords]
    if any(isinstance(a, ast.Starred) for c in calls for a in c.args) or any(k.arg is None for k in keywords):
        return None
    given = [c.args[place] for c in calls if place < len(c.args)]
    given += [k.value for k in keywords if k.arg == name]
    held = {value_type(e) for e in given if not is_none(e)}
    found = held.pop() if len(held) == 1 else None
    return f"{found} | None" if found is not None and any(map(is_none, given)) else found


def namedtuple_class(node: ast.stmt, calls: list[ast.Call]) -> Tupled | None:
    target, call = assigned_name(node), node.value if isinstance(node, ast.Assign) else None
    if target is None or not isinstance(call, ast.Call) or called_name(call) != "namedtuple":
        return None
    names = field_names(call.args[1]) if len(call.args) == 2 and not call.keywords else None
    if not names or string_literal(call.args[0]) != target:
        return None
    made = [c for c in calls if called_name(c) == target]
    return Tupled(target, {n: field_type(made, i, n) for i, n in enumerate(names)})


def imports_named_tuple(tree: ast.Module) -> bool:
    return any(
        isinstance(s, ast.ImportFrom) and s.module == "typing" and any(a.name == "NamedTuple" for a in s.names)
        for s in tree.body
    )


def shares_a_line(tree: ast.Module, maker: ast.stmt) -> bool:
    beside = [pair for pair in pairwise(tree.body) if maker in pair]
    return any(first.end_lineno == second.lineno for first, second in beside)


def namedtuple_fix(tree: ast.Module, stmt: ast.ImportFrom) -> Fix | None:
    calls = calls_within(tree)
    makers = [s for s in tree.body if "namedtuple" in ast.dump(s) and not isinstance(s, ast.ImportFrom)]
    classes = [(s, made) for s in makers if (made := namedtuple_class(s, calls)) is not None]
    if not classes or len(classes) < len(makers) or any(shares_a_line(tree, s) for s in makers):
        return None
    unknown = [name for _, made in classes for name in made.unknown]
    if unknown:
        told = ", ".join(unknown)
        return help_only(f"write each as a `NamedTuple` class; its calls do not show the type of {told}")
    kept = [tree_text(a) for a in stmt.names if a.name != "namedtuple"]
    lines = [f"from {stmt.module} import {', '.join(kept)}"] if kept else []
    lines += [] if imports_named_tuple(tree) else ["from typing import NamedTuple"]
    edits = [replaced(stmt, NEXT_LINE.join(lines)) if lines else deleted_lines(stmt)]
    edits += [replaced(s, made.text) for s, made in classes]
    message = "write each as a `NamedTuple` class with the types its calls pass"
    return Fix(message, Applicability.UNSAFE, tuple(edits))


def with_default(name: str) -> dict[str, tuple[Variant, ...]]:
    owner = internal_name(MODULE, name)
    return {
        f"{owner}.get": (Variant(f"{owner}.$get_or", 1, "default"),),
        f"{owner}.pop": (
            Variant(f"{owner}.$pop_or", 1, "default"),
            Variant(f"{owner}.$pop_given", 1, "default", Picked.GIVEN),
        ),
    }


LIBRARY = Library(
    MODULE,
    gathers=(internal_name(MODULE, "deque__of"),),
    sources=defined_in(MODULE),
    overloads={
        "deque": (("deque__of", gives_items),),
        "OrderedDict": (("OrderedDict__of", gives_items),),
        "Counter": (("Counter__of", lambda c: bool(c.args)),),
        "ChainMap": (("ChainMap__of", lambda c: bool(c.args)),),
    },
    only_as={
        "defaultdict": "as `defaultdict(list)` with a factory and in an annotation such as "
        "`defaultdict[str, list[int]]`",
    },
    variants={
        name: found
        for owner in ("Counter", "OrderedDict", "ChainMap", "defaultdict")
        for name, found in with_default(owner).items()
    },
    copied=(internal_name(MODULE, "defaultdict"),),
    typing_names={
        "ChainMap": "ChainMap",
        "Counter": "Counter",
        "DefaultDict": "defaultdict",
        "Deque": "deque",
        "OrderedDict": "OrderedDict",
    },
    refused={"collections.namedtuple": Refusal(NAMEDTUPLE, fix=namedtuple_fix)},
    forms=CollectionsForms,
    contained={"deque": "$items", "Counter": "$counts", "OrderedDict": "$data", "defaultdict": "$data"},
    pure=("Counter", "OrderedDict", "defaultdict", "deque"),
)

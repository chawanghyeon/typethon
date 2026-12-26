import ast

from typethon.diagnostics.errors import Applicability, Edit, Fix, replaced, span_of
from typethon.libraries.collections.forms import MODULE, CollectionsForms
from typethon.middle.library import Library, Picked, Refusal, Variant, defined_in, internal_name
from typethon.syntax.astutil import placed
from typethon.syntax.calls import called_name
from typethon.syntax.comprehensions import items_written
from typethon.syntax.expressions import string_literal
from typethon.syntax.statements import assigned_name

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


def namedtuple_class(node: ast.stmt) -> str | None:
    target, call = assigned_name(node), node.value if isinstance(node, ast.Assign) else None
    if target is None or not isinstance(call, ast.Call) or called_name(call) != "namedtuple":
        return None
    names = field_names(call.args[1]) if len(call.args) == 2 and not call.keywords else None
    if not names or string_literal(call.args[0]) != target:
        return None
    return "\n".join([f"class {target}(NamedTuple):", *(f"    {n}: int" for n in names)])


def imports_named_tuple(tree: ast.Module) -> bool:
    return any(
        isinstance(s, ast.ImportFrom) and s.module == "typing" and any(a.name == "NamedTuple" for a in s.names)
        for s in tree.body
    )


def namedtuple_fix(tree: ast.Module, stmt: ast.ImportFrom) -> Fix | None:
    classes = [
        (s, namedtuple_class(s)) for s in tree.body if "namedtuple" in ast.dump(s) and not isinstance(s, ast.ImportFrom)
    ]
    if not classes or any(text is None for _, text in classes):
        return None
    kept = [a.name for a in stmt.names if a.name != "namedtuple"]
    lines = [f"from {stmt.module} import {', '.join(kept)}"] if kept else []
    lines += [] if imports_named_tuple(tree) else ["from typing import NamedTuple"]
    edits = [replaced(stmt, "\n".join(lines))] if lines else [Edit(span_of(stmt), "")]
    edits += [replaced(s, text) for s, text in classes if text is not None]
    message = "write each as a `NamedTuple` class; its fields are `int` and need their real types"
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

import ast
from collections.abc import Container

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.libraries.pydantic.fields import DATACLASS_MODEL
from typethon.syntax.annotation_parts import named_base
from typethon.syntax.astutil import placed, tree_text
from typethon.syntax.expressions import named
from typethon.syntax.imports import imports_in
from typethon.syntax.names import read_names
from typethon.syntax.walk import Transformer, walk

ZONED_NAMES = ("AwareDatetime", "NaiveDatetime")
DATACLASSES = "pydantic.dataclasses"
MODEL_IMPORT = "from pydantic import BaseModel, Field"


class Unaliased(Transformer):
    def __init__(self, names: dict[str, str]) -> None:
        self.names = names

    def visit_Name(self, node: ast.Name) -> ast.Name:
        if node.id in self.names:
            return placed(ast.Name(self.names[node.id], node.ctx), node)
        return node


def is_maker(e: ast.expr, name: str) -> bool:
    return named(e, (name,)) or (isinstance(e, ast.Call) and is_maker(e.func, name))


def as_model(node: ast.ClassDef, name: str, kind: str = "a pydantic dataclass") -> None:
    for d in node.decorator_list:
        if isinstance(d, ast.Call) and is_maker(d, name) and (d.args or d.keywords):
            raise error_at(
                d,
                Code.UNSUPPORTED_SYNTAX,
                f"typethon reads {kind} as a model, and `{tree_text(d)}` has options a model sets in `model_config`",
                help_only("write `@dataclass` alone, or the class as a `BaseModel` with `model_config`"),
            )
    node.decorator_list = [d for d in node.decorator_list if not is_maker(d, name)]
    vars(node)[DATACLASS_MODEL] = True
    node.bases.insert(0, placed(ast.Name("BaseModel", ast.Load()), node))
    for stmt in node.body:
        value = stmt.value if isinstance(stmt, ast.AnnAssign) else None
        if isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "field":
            value.func = placed(ast.Name("Field", ast.Load()), value.func)


def with_one_root(tree: ast.Module) -> None:
    made = [n for n in tree.body if isinstance(n, ast.ClassDef) and vars(n).get(DATACLASS_MODEL)]
    for node in made:
        if any(named_base(b) in {n.name for n in made} for b in node.bases):
            node.bases = [b for b in node.bases if not named(b, ("BaseModel",))]


def dataclass_models(tree: ast.Module, at: ast.ImportFrom, errors: Diagnostics) -> None:
    name = at.names[0].asname or at.names[0].name
    [models] = ast.parse(MODEL_IMPORT).body
    tree.body[tree.body.index(at)] = placed(models, at)
    for node in tree.body:
        if isinstance(node, ast.ClassDef) and any(is_maker(d, name) for d in node.decorator_list):
            with errors.within():
                as_model(node, name)
    with_one_root(tree)


def pydantic_dataclasses(tree: ast.Module, errors: Diagnostics) -> None:
    for node in list(tree.body):
        if not isinstance(node, ast.ImportFrom) or node.level or node.module != DATACLASSES:
            continue
        if [a.name for a in node.names] != ["dataclass"]:
            message = "typethon takes `from pydantic.dataclasses import dataclass`, and nothing else from there"
            with errors.within():
                raise error_at(node, Code.UNRESOLVED_IMPORT, message)
            continue
        dataclass_models(tree, node, errors)


def plain_names_of(tree: ast.Module, module: str | None) -> set[str]:
    return {i.name for i in imports_in(tree) if i.module == module and not i.whole and not i.aliased}


def unalias_pydantic(tree: ast.Module, errors: Diagnostics, modules: Container[str | None]) -> None:
    pydantic_dataclasses(tree, errors)
    taken = read_names(tree)
    names: dict[str, str] = {}
    for node in tree.body:
        if not isinstance(node, ast.ImportFrom) or node.level or node.module not in modules:
            continue
        direct = plain_names_of(tree, node.module)
        for alias in node.names:
            free = alias.name in direct or (alias.name not in taken and alias.name not in names.values())
            if alias.asname not in (None, alias.name) and free:
                names[str(alias.asname)] = alias.name
                alias.asname = None
    if names:
        Unaliased(names).visit(tree)
    name_datetimes(tree, errors)


def name_datetimes(tree: ast.Module, errors: Diagnostics) -> None:
    imported = imports_in(tree)
    zoned = [i for i in imported if i.module == "pydantic" and not i.whole and i.name in ZONED_NAMES]
    times = [i for i in imported if i.module == "datetime"]
    if not zoned or any(i.name == "datetime" and not i.whole and not i.aliased for i in times):
        return
    names = {i.name: f"${i.name}" for i in zoned}
    errors.shown.update({made: name for name, made in names.items()})
    for i in zoned:
        i.alias.name = names[i.name]
    Unaliased(names).visit(tree)
    if not any(i.whole for i in times):
        at = tree.body.index(zoned[0].statement)
        tree.body.insert(at, placed(ast.Import([ast.alias("datetime")]), zoned[0].statement))


def mentioned(item: ast.stmt, names: Container[str]) -> str | None:
    if not isinstance(item, ast.AnnAssign):
        return None
    return next((n.id for n in walk(item.annotation) if named(n, names)), None)


def refuse_typed_dicts(tree: ast.Module, names: Container[str], errors: Diagnostics, roots: Container[str]) -> None:
    for node in tree.body:
        if not (isinstance(node, ast.ClassDef) and any(named(b, roots) for b in node.bases)):
            continue
        for item in node.body:
            used = mentioned(item, names)
            if used is not None:
                message = f"a model reads and writes its fields as JSON, which the TypedDict `{used}` is not yet"
                with errors.within():
                    raise error_at(item, Code.UNSUPPORTED_SYNTAX, message, help_only(f"make `{used}` a model"))

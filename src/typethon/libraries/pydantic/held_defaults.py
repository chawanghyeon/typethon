import ast
from collections.abc import Container

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.libraries.pydantic.fields import UNCHANGING, FieldDecl, ModelDecl
from typethon.middle.natives import COPIED
from typethon.middle.program import Program
from typethon.middle.special import runs_user_code, uncopied
from typethon.middle.types import Type, show
from typethon.syntax.annotation_parts import immutable
from typethon.syntax.astutil import source_text
from typethon.syntax.expressions import named
from typethon.syntax.names import read_names, untaken
from typethon.syntax.new_nodes import called, declaring, loaded
from typethon.syntax.walk import copied, walk
from typethon.validate.exports import bound_by

MAKES_NEW = ("uuid4",)


def known_names(tree: ast.Module) -> set[str]:
    return {*read_names(tree), *(name for stmt in tree.body for name in bound_by(stmt))}


def works_out(default: ast.expr, functions: Container[str]) -> bool:
    if isinstance(default, ast.Lambda):
        return False
    calls = [node.func for node in walk(default) if isinstance(node, ast.Call)]
    return any(isinstance(func, ast.Attribute) or named(func, functions) or named(func, MAKES_NEW) for func in calls)


def hold_defaults(
    tree: ast.Module, decl: ModelDecl, functions: Container[str], taken: set[str], errors: Diagnostics
) -> None:
    fields = {f.node: f for f in [*decl.fields, *decl.privates]}
    for f in [fields[item] for item in decl.node.body if isinstance(item, ast.AnnAssign) and item in fields]:
        if f.default is None or decl.type_vars or not works_out(f.default, functions):
            continue
        name = untaken(f"{decl.name}__{f.name}", taken)
        errors.shown[name] = source_text(f.default)
        made = declaring(name, f.annotation, copied(f.default), f.default)
        tree.body.insert(tree.body.index(decl.node), made)
        held = loaded(name, f.default)
        f.written = f.default if f.written is None else f.written
        f.held = decl.name
        f.default = held if immutable(f.annotation, UNCHANGING) else called(COPIED, [held], held)


def copies_apart(prog: Program, t: Type) -> bool:
    owned = {name: rules for name, rules in prog.class_rules.items() if not rules.handle}
    ends = runs_user_code(prog.funcs, prog.classes, t, ("__del__",))
    return not ends and not uncopied(prog.funcs, prog.classes, owned, t)


def check_held(prog: Program, decl: ModelDecl, errors: Diagnostics) -> None:
    types = prog.classes[decl.name].fields if decl.name in prog.classes else {}
    for f, maker in [*((f, "Field") for f in decl.fields), *((p, "PrivateAttr") for p in decl.privates)]:
        t = types.get(f.name) if f.held == decl.name else None
        if t is not None and not copies_apart(prog, t):
            with errors.within():
                refuse_held(f, maker, t)


def refuse_held(f: FieldDecl, maker: str, t: Type) -> None:
    at = f.node if f.written is None else f.written
    raise error_at(
        at,
        Code.INVALID_COPY,
        f"each object takes a copy of the default of `{f.name}`, and {show(t)} cannot be copied",
        help_only(f"write `{maker}(default_factory=lambda: {source_text(at)})`, which makes one for each object"),
    )

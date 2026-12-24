import ast

from typethon.middle.natives import built
from typethon.syntax.astutil import tree_text
from typethon.syntax.declarations import field_name
from typethon.syntax.statements import is_docstring
from typethon.syntax.walk import walk
from typethon.validate.class_shape import initializer, is_field
from typethon.validate.dataclass_shape import Options, class_options, field_info

POST_INIT = "__post_init__"


def defined(node: ast.ClassDef, name: str) -> ast.FunctionDef | None:
    return next((i for i in node.body if isinstance(i, ast.FunctionDef) and i.name == name), None)


def fields_of(node: ast.ClassDef) -> list[ast.AnnAssign] | None:
    items = [item for item in node.body if is_field(item)]
    infos = [field_info(item) for item in items]
    known = all(info.factory is None and not info.kw_only and info.shown for info in infos)
    return items if known else None


def parameter(item: ast.AnnAssign) -> str:
    default = field_info(item).default
    given = "" if default is None else f" = {tree_text(default)}"
    return f"{field_name(item)}: {tree_text(item.annotation)}{given}"


def written_methods(node: ast.ClassDef, above: list[ast.AnnAssign], own: list[ast.AnnAssign]) -> str:
    inherited, names = [field_name(i) for i in above], [field_name(i) for i in own]
    lines = [f"def __init__({', '.join(['self', *map(parameter, [*above, *own])])}) -> None:"]
    lines += [f"    super().__init__({', '.join(inherited)})"] if inherited else []
    lines += [f"    self.{name} = {name}" for name in names] or ["    pass"]
    shown = ", ".join(f"{name}={{self.{name}!r}}" for name in [*inherited, *names])
    return "\n".join([*lines, "def __repr__(self) -> str:", f"    return f'{node.name}({shown})'"])


def with_methods(node: ast.ClassDef, above: list[ast.AnnAssign], own: list[ast.AnnAssign]) -> None:
    made = [m for m in built(written_methods(node, above, own), node) if isinstance(m, ast.FunctionDef)]
    after = defined(node, POST_INIT)
    if after is not None:
        made[0].body += [s for s in after.body if not is_docstring(s)]
    kept = [item for item in node.body if item is not after]
    node.body = [*kept, *(m for m in made if defined(node, m.name) is None)]
    node.decorator_list = []
    for item in own:
        item.value = None


def writable(node: ast.ClassDef) -> bool:
    options, after = class_options(node), defined(node, POST_INIT)
    leaves = after is not None and any(isinstance(n, ast.Return) for n in walk(after))
    return options in (Options(), Options(eq=False)) and initializer(node) is None and not leaves


def write_exception_dataclasses(classes: dict[str, ast.ClassDef]) -> None:
    fields: dict[str, list[ast.AnnAssign]] = {}
    for name, node in classes.items():
        base = tree_text(node.bases[0])
        if not node.decorator_list or not writable(node):
            continue
        own, above = fields_of(node), fields.get(base, [])
        if own is None or (above and defined(node, POST_INIT) is not None):
            continue
        fields[name] = [*above, *own]
        with_methods(node, above, own)

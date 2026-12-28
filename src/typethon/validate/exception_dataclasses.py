import ast

from typethon.diagnostics.errors import Diagnostics
from typethon.middle.natives import built
from typethon.syntax.astutil import tree_text
from typethon.syntax.declarations import field_name
from typethon.syntax.expressions import named
from typethon.syntax.names import plain_names
from typethon.syntax.scopes import holder, scope_table, scopes_in
from typethon.syntax.statements import is_docstring
from typethon.syntax.walk import copied, walk
from typethon.validate.class_shape import changes_self, initializer, is_field
from typethon.validate.dataclass_shape import Options, class_options, field_info, needs_default

POST_INIT = "__post_init__"
STARTED = "$post_init"
Fields = dict[str, ast.AnnAssign]


def defined(node: ast.ClassDef, name: str) -> ast.FunctionDef | None:
    return next((i for i in node.body if isinstance(i, ast.FunctionDef) and i.name == name), None)


def fields_of(node: ast.ClassDef) -> Fields | None:
    items = [item for item in node.body if is_field(item)]
    infos = [field_info(item) for item in items]
    known = all(info.factory is None and not info.kw_only and info.shown for info in infos)
    return {field_name(item): item for item in items} if known else None


def parameter(item: ast.AnnAssign) -> str:
    default = field_info(item).default
    given = "" if default is None else f" = {tree_text(default)}"
    return f"{field_name(item)}: {tree_text(item.annotation)}{given}"


def written_methods(above: Fields, own: Fields, started: bool) -> str:
    names = [*(above | own)]
    lines = [f"def __init__({', '.join(['self', *map(parameter, (above | own).values())])}) -> None:"]
    lines += [f"    super().__init__({', '.join(above)})"] if above else []
    lines += [f"    self.{name} = {name}" for name in names if name not in above]
    lines += [f"    self.{STARTED}()"] if started else [] if names else ["    pass"]
    shown = ", ".join(f"{name}={{self.{name}!r}}" for name in names)
    return "\n".join([*lines, "def __repr__(self) -> str:", f"    return f'{{type(self).__name__}}({shown})'"])


def reads_fields(after: ast.FunctionDef, own: Fields) -> bool:
    return not own.keys().isdisjoint(plain_names(walk(after)))


def reads_module(after: ast.FunctionDef, own: Fields) -> bool:
    scopes = scopes_in(scope_table(after))
    return any(own.keys() & {r.id for r in s.reads if holder(s, r.id) is None}.union(s.outer) for s in scopes)


def settle_defaults(fields: Fields, errors: Diagnostics) -> None:
    items = list(fields.values())
    given = [field_info(item).default is not None for item in items]
    late = next((item for i, item in enumerate(items) if not given[i] and any(given[:i])), None)
    if late is None:
        return
    errors.record(needs_default(late))
    for item in items:
        item.value = None


def starts_base(after: ast.FunctionDef) -> bool:
    return any(isinstance(n, ast.Call) and named(n.func, ("super",)) for n in walk(after))


def unwritten(after: ast.FunctionDef | None, above: Fields, own: Fields) -> bool:
    return after is not None and (bool(above) or (reads_module(after, own) and starts_base(after)))


def with_methods(node: ast.ClassDef, above: Fields, own: Fields) -> None:
    after = defined(node, POST_INIT)
    started = after is not None and reads_fields(after, own) and not starts_base(after)
    made = [m for m in built(written_methods(above, own, started), node) if isinstance(m, ast.FunctionDef)]
    if after is not None and started:
        after.name = STARTED
        changes_self(after)
    elif after is not None:
        made[0].body += [s for s in after.body if not is_docstring(s)]
    left_out: list[ast.stmt] = [after] if after is not None and not started else []
    left_out += [item for name, item in own.items() if name in above]
    kept = [item for item in node.body if item not in left_out]
    node.body = [*kept, *(m for m in made if defined(node, m.name) is None)]
    node.decorator_list = []
    for item in own.values():
        item.value = None


def writable(node: ast.ClassDef) -> bool:
    options, after = class_options(node), defined(node, POST_INIT)
    leaves = after is not None and any(isinstance(n, ast.Return) for n in walk(after))
    return options in (Options(), Options(eq=False)) and initializer(node) is None and not leaves


def write_exception_dataclasses(classes: dict[str, ast.ClassDef], errors: Diagnostics) -> None:
    fields: dict[str, Fields] = {}
    for name, node in classes.items():
        above = fields.get(tree_text(node.bases[0]), {})
        if not node.decorator_list and initializer(node) is None:
            fields[name] = above
        own = fields_of(node) if node.decorator_list and writable(node) else None
        if own is None or unwritten(defined(node, POST_INIT), above, own):
            continue
        settle_defaults(above | own, errors)
        fields[name] = above | {held: copied(item) for held, item in own.items()}
        with_methods(node, above, own)

import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import LOST_TYPE, Diagnostics, error_at
from typethon.middle.function_names import WRITTEN_IN
from typethon.middle.special import MADE_IN_ORDER
from typethon.syntax.annotation_parts import name_of, unquoted
from typethon.syntax.astutil import placed, source_at
from typethon.syntax.declarations import field_name
from typethon.syntax.loose_types import loose_annotation
from typethon.syntax.new_nodes import loaded
from typethon.syntax.walk import copied
from typethon.validate.class_shape import changes_self, initializer, is_field, linear_order, members
from typethon.validate.dataclass_shape import (
    Factory,
    FieldInfo,
    class_options,
    factory_expr,
    field_info,
    keyword_only_field,
    needs_default,
)
from typethon.validate.module import Module
from typethon.validate.type_names import type_var_bound

POST_INIT = "__post_init__"
NOT_STARTED = "not_started"
ORDERINGS = (("__lt__", "<", False), ("__le__", "<", True), ("__gt__", ">", False), ("__ge__", ">", True))


def prepare_dataclasses(classes: list[ast.ClassDef]) -> None:
    for cls in classes:
        method = post_init(cls)
        if method is not None:
            changes_self(method)
        options = class_options(cls)
        if options is None or not options.kw_only or initializer(cls) is not None:
            continue
        for item in cls.body:
            if is_field(item) and field_info(item).kw_only is None:
                keyword_only_field(item)


def post_init(cls: ast.ClassDef) -> ast.FunctionDef | None:
    if NOT_STARTED in vars(cls):
        return None
    return next((m for m in cls.body if isinstance(m, ast.FunctionDef) and m.name == POST_INIT), None)


def ordered_fields(cls: ast.ClassDef) -> list[ast.AnnAssign]:
    items = [item for item in cls.body if is_field(item)]
    defaulted = False
    for item in items:
        info = field_info(item)
        if info.kw_only:
            continue
        if info.default is not None or info.factory is not None:
            defaulted = True
        elif defaulted:
            raise needs_default(item)
    return items


def add_initializer(cls: ast.ClassDef) -> None:
    if class_options(cls) is None or initializer(cls) is not None:
        return
    items = ordered_fields(cls)
    infos = [field_info(item) for item in items]
    if post_init(cls) is not None or any(info.kw_only or info.factory is not None for info in infos):
        made = generated_initializer(cls, items, infos)
        if WRITTEN_IN in vars(cls):
            vars(made)[WRITTEN_IN] = vars(cls)[WRITTEN_IN]
        cls.body.append(made)


def parameter_default(item: ast.AnnAssign, info: FieldInfo) -> ast.expr | None:
    if info.factory is not None:
        return placed(Factory(value=factory_expr(info.factory)), item)
    return None if info.default is None else copied(info.default)


def generated_initializer(cls: ast.ClassDef, items: list[ast.AnnAssign], infos: list[FieldInfo]) -> ast.FunctionDef:
    pairs = list(zip(items, infos, strict=True))
    receiver = "$self" if "self" in map(field_name, items) else "self"
    positional = [(item, info) for item, info in pairs if not info.kw_only]
    keyword = [(item, info) for item, info in pairs if info.kw_only]

    def parameter(item: ast.AnnAssign) -> ast.arg:
        known = loose_annotation(item.target) is None
        held = copied(item.annotation) if known else loaded(LOST_TYPE, item)
        owned = ast.Subscript(loaded("own", item), held, ast.Load())
        return placed(ast.arg(field_name(item), placed(owned, item.annotation)), item)

    defaults = [parameter_default(item, info) for item, info in positional]
    args = ast.arguments(
        posonlyargs=[],
        args=[placed(ast.arg(receiver, None), cls), *(parameter(item) for item, _ in positional)],
        vararg=None,
        kwonlyargs=[parameter(item) for item, _ in keyword],
        kw_defaults=[parameter_default(item, info) for item, info in keyword],
        kwarg=None,
        defaults=[d for d in defaults if d is not None],
    )
    stores: list[ast.stmt] = [
        placed(
            ast.Assign(
                [placed(ast.Attribute(loaded(receiver, item), field_name(item), ast.Store()), item)],
                loaded(field_name(item), item),
            ),
            item,
        )
        for item in items
    ]
    init = ast.FunctionDef(
        name="__init__",
        args=args,
        body=stores or [placed(ast.Pass(), cls)],
        decorator_list=[],
        returns=placed(ast.Constant(None), cls),
    )
    vars(init)[MADE_IN_ORDER] = [field_name(item) for item in items]
    return placed(init, cls)


def ordered_by_decorator(cls: ast.ClassDef) -> bool:
    options = class_options(cls)
    return options is not None and options.order


def ranks_equals(item: ast.AnnAssign, known: dict[str, ast.ClassDef]) -> bool:
    cls = known.get(name_of(unquoted(item.annotation)))
    family = [] if cls is None else [cls, *linear_order(cls, known)]
    return any(ordered_by_decorator(c) or not members(c).keys().isdisjoint(("__le__", "__ge__")) for c in family)


def ordering_source(cls: str, fields: list[tuple[str, bool]]) -> str:
    lines: list[str] = []
    for method, sign, last in ORDERINGS:
        lines.append(f'def {method}(self, other: "{cls}") -> bool:')
        for n, ranked in fields:
            asked = f"{sign}=" if last and ranked else sign
            lines += [f"    if self.{n} != other.{n}:", f"        return self.{n} {asked} other.{n}"]
        lines.append(f"    return {last}")
    return "\n".join(lines)


def compared_fields(cls: ast.ClassDef, known: dict[str, ast.ClassDef]) -> list[tuple[str, bool]]:
    built = [c for c in reversed([cls, *linear_order(cls, known)]) if c.decorator_list]
    items = {field_name(item): item for c in built for item in c.body if is_field(item)}
    return [(name, ranks_equals(item, known)) for name, item in items.items() if field_info(item).compare]


def order_dataclass(cls: ast.ClassDef, known: dict[str, ast.ClassDef], params: tuple[str, ...]) -> None:
    if not ordered_by_decorator(cls):
        return
    defined = members(cls)
    clash = next((defined[name] for name, _, _ in ORDERINGS if name in defined), None)
    if clash is not None:
        raise error_at(
            clash,
            Code.INVALID_CLASS_DEFINITION,
            f"`@dataclass(order=True)` writes `{clash.name}`, and CPython raises TypeError if the class defines it",
        )
    name = f"{cls.name}[{', '.join(params)}]" if params else cls.name
    cls.body += source_at(ordering_source(name, compared_fields(cls, known)), cls)


def add_orderings(module: Module, errors: Diagnostics) -> None:
    known = {cls.name: cls for cls in module.classes}
    bounds = {name: type_var_bound(made) for name, made in module.type_vars.items()}
    known |= {name: known[bound] for name, bound in bounds.items() if bound is not None and bound in known}
    for cls in module.classes:
        with errors.within():
            order_dataclass(cls, known, module.generic_classes.get(cls.name, ()))

import ast
import copy

from typethon.astutil import field_name, placed
from typethon.class_shape import initializer, is_field
from typethon.codes import Code
from typethon.dataclass_shape import (
    Factory,
    FieldInfo,
    class_options,
    factory_expr,
    field_info,
    keyword_only_field,
)
from typethon.errors import error_at
from typethon.syntax import loaded

POST_INIT = "__post_init__"


def changes_self(method: ast.FunctionDef) -> None:
    receiver = method.args.args[0]
    if receiver.annotation is None:
        changed = ast.Subscript(loaded("inout", receiver), loaded("Self", receiver), ast.Load())
        receiver.annotation = placed(changed, receiver)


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
            raise error_at(
                item,
                Code.INVALID_CLASS_DEFINITION,
                f"field `{field_name(item)}` needs a default because an earlier field has one, as in CPython",
            )
    return items


def add_initializers(classes: list[ast.ClassDef]) -> None:
    for cls in classes:
        if class_options(cls) is None or initializer(cls) is not None:
            continue
        items = ordered_fields(cls)
        infos = [field_info(item) for item in items]
        if post_init(cls) is not None or any(info.kw_only or info.factory is not None for info in infos):
            cls.body.append(generated_initializer(cls, items, infos))


def parameter_default(item: ast.AnnAssign, info: FieldInfo) -> ast.expr | None:
    if info.factory is not None:
        return placed(Factory(value=factory_expr(info.factory)), item)
    return None if info.default is None else copy.deepcopy(info.default)


def generated_initializer(cls: ast.ClassDef, items: list[ast.AnnAssign], infos: list[FieldInfo]) -> ast.FunctionDef:
    pairs = list(zip(items, infos, strict=True))
    positional = [(item, info) for item, info in pairs if not info.kw_only]
    keyword = [(item, info) for item, info in pairs if info.kw_only]

    def parameter(item: ast.AnnAssign) -> ast.arg:
        owned = ast.Subscript(loaded("own", item), copy.deepcopy(item.annotation), ast.Load())
        return placed(ast.arg(field_name(item), placed(owned, item.annotation)), item)

    defaults = [parameter_default(item, info) for item, info in positional]
    args = ast.arguments(
        posonlyargs=[],
        args=[placed(ast.arg("self", None), cls), *(parameter(item) for item, _ in positional)],
        vararg=None,
        kwonlyargs=[parameter(item) for item, _ in keyword],
        kw_defaults=[parameter_default(item, info) for item, info in keyword],
        kwarg=None,
        defaults=[d for d in defaults if d is not None],
    )
    stores: list[ast.stmt] = [
        placed(
            ast.Assign(
                [placed(ast.Attribute(loaded("self", item), field_name(item), ast.Store()), item)],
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
    return placed(init, cls)

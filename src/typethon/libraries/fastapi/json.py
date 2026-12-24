import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.fastapi.generators import assigned_media
from typethon.libraries.fastapi.params import Unit
from typethon.libraries.fastapi.web_model import INDENT, NEWLINE, NON_STR, ORJSON, SORT, TEXT_SCHEMA, UJSON
from typethon.syntax.annotation_parts import union_parts
from typethon.syntax.astutil import source_text
from typethon.syntax.calls import keyword_values, sole_arg
from typethon.syntax.statements import is_docstring
from typethon.syntax.walk import walk

LIBRARY = {"UJSONResponse": UJSON, "ORJSONResponse": ORJSON | NON_STR}
OPTIONS = {
    "OPT_INDENT_2": INDENT,
    "OPT_SORT_KEYS": SORT,
    "OPT_APPEND_NEWLINE": NEWLINE,
    "OPT_NON_STR_KEYS": NON_STR,
    "OPT_SERIALIZE_NUMPY": 0,
}
SHAPE = (
    '`media_type = "application/json"` and '
    "`def render(self, content) -> bytes: return orjson.dumps(content, option=...)`"
)
BASES = ("Response", "JSONResponse")


def library_style(unit: Unit, e: ast.expr) -> int | None:
    path = unit.imports.web_path(e)
    return None if path is None else LIBRARY.get(path.rsplit(".", 1)[-1])


def option_bits(unit: Unit, e: ast.expr) -> int:
    joined = union_parts(e)
    if joined is not None:
        return option_bits(unit, joined[0]) | option_bits(unit, joined[1])
    q = unit.imports.qualified(e)
    name = q.removeprefix("orjson.") if q is not None and q.startswith("orjson.") else None
    if name not in OPTIONS:
        raise error_at(
            e,
            Code.UNSUPPORTED_SYNTAX,
            f"`{source_text(e)}` is not supported: typethon writes the options of `orjson.dumps` "
            f"{', '.join(f'`{n}`' for n in OPTIONS)} only",
            help_only("leave the option out, or write the JSON as `JSONResponse` does"),
        )
    return OPTIONS[name]


def dumps_options(unit: Unit, call: ast.Call, content: str) -> int | None:
    first = sole_arg(call)
    if unit.imports.qualified(call.func) != "orjson.dumps" or not isinstance(first, ast.Name) or first.id != content:
        return None
    given = keyword_values(call)
    if len(given) != len(call.keywords) or any(k != "option" for k in given):
        raise error_at(
            call,
            Code.UNSUPPORTED_SYNTAX,
            "`orjson.dumps` takes the value and `option` here: `default` calls a function while the answer is written",
            help_only("write `orjson.dumps(content, option=...)`"),
        )
    return ORJSON | (option_bits(unit, given["option"]) if "option" in given else 0)


def rendered(unit: Unit, render: ast.FunctionDef) -> int | None:
    names = [a.arg for a in render.args.args]
    plain = not (render.args.vararg or render.args.kwarg or render.args.kwonlyargs or render.args.posonlyargs)
    body = [s for s in render.body if not isinstance(s, ast.Assert) and not is_docstring(s)]
    done = body[0] if len(body) == 1 else None
    if not plain or len(names) != 2 or not isinstance(done, ast.Return) or not isinstance(done.value, ast.Call):
        return None
    return dumps_options(unit, done.value, names[1])


def media_of(cls: ast.ClassDef) -> str | None:
    found = [assigned_media(s) for s in cls.body]
    return next((m for m in found if m is not None), None)


def class_style(unit: Unit, e: ast.expr) -> int | None:
    cls = unit.defined(e)
    if not isinstance(cls, ast.ClassDef) or not any(unit.imports.web_name(b) in BASES for b in cls.bases):
        return None
    renders = [s for s in cls.body if isinstance(s, ast.FunctionDef) and s.name == "render"]
    style = rendered(unit, renders[0]) if len(renders) == 1 else None
    if style is None:
        return None
    others = [s for s in cls.body if s is not renders[0] and not is_docstring(s)]
    if len(others) != 1 or media_of(cls) != "application/json":
        raise error_at(
            cls,
            Code.UNSUPPORTED_SYNTAX,
            f"a response class that renders with `orjson` holds {SHAPE} and nothing else",
            help_only('write `media_type = "application/json"` and nothing else beside `render`'),
        )
    return style if any(unit.imports.web_name(b) == "JSONResponse" for b in cls.bases) else style | TEXT_SCHEMA


def response_style(unit: Unit, e: ast.expr) -> int | None:
    found = library_style(unit, e)
    return found if found is not None else class_style(unit, e)


def is_orjson_import(node: ast.stmt) -> bool:
    if isinstance(node, ast.ImportFrom):
        return node.module == "orjson" and not node.level
    return isinstance(node, ast.Import) and all(a.name.split(".")[0] == "orjson" for a in node.names)


def bound_by(node: ast.stmt) -> set[str]:
    assert isinstance(node, ast.Import | ast.ImportFrom)
    return {a.asname or a.name.split(".")[0] for a in node.names}


def without_unused_orjson(body: list[ast.stmt]) -> list[ast.stmt]:
    imports = [n for n in body if is_orjson_import(n)]
    if not imports:
        return body
    rest = [n for n in body if not is_orjson_import(n)]
    used = {n.id for s in rest for n in walk(s) if isinstance(n, ast.Name)}
    return [n for n in body if not is_orjson_import(n) or bound_by(n) & used]

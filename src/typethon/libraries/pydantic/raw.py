import ast

from typethon.codegen.c_names import ctype
from typethon.codegen.values import zero
from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced, written_after
from typethon.libraries.json.codec import read_into
from typethon.libraries.json.crossing import JsonUse
from typethon.libraries.json.names import checked_name
from typethon.libraries.pydantic.fields import (
    DATACLASS_MODEL,
    FieldDecl,
    ModelDecl,
    Validator,
    checks_default,
    raw_validators,
    validators_of,
)
from typethon.libraries.pydantic.source import parsed, validated
from typethon.libraries.pydantic.types import expand
from typethon.middle.library import CText, DerivedCall, Site
from typethon.middle.natives import PREFIX
from typethon.middle.types import (
    BOOL,
    JSONV,
    STR,
    TO_ANY,
    ClassT,
    EnumT,
    Mode,
    OpaqueT,
    SetT,
    Type,
    json_native,
    parted,
    show,
)
from typethon.syntax.annotation_parts import annotation_members, generic_name, subscripts, unquoted
from typethon.syntax.astutil import placed, source_text, tree_text, write_as
from typethon.syntax.contracts import INOUT, contract_of, lends_result
from typethon.syntax.expressions import is_none, named
from typethon.syntax.new_nodes import called, loaded
from typethon.syntax.walk import copied, walk

INPUT, OUTPUT = f"{PREFIX}model_input", f"{PREFIX}model_output"
READ = "model_read"
ANY_METHOD = "$model_any_"
BEFORE = "$model_before_"
HOOK = "$model_hook_"
JSON = "JsonValue"
ANY_NEEDS = (("typing", "Any"),)
ANY_FIX = "write `Any`"
JSON_TEXTS = {
    "datetime": "{}.isoformat()",
    "date": "{}.isoformat()",
    "time": "{}.isoformat()",
    "timedelta": "{}.total_seconds()",
    "Decimal": "str({})",
    "UUID": "str({})",
}
BEFORE_SHAPE = "a `before` model validator is a `@classmethod` that takes `cls` and the data"


def any_instead(annotation: ast.expr, message: str) -> CompileError:
    fix = Fix(ANY_FIX, Applicability.UNSAFE, (replaced(annotation, "Any"),), ANY_NEEDS)
    return error_at(annotation, Code.INVALID_TYPE_FORM, message, fix)


def takes_any(annotation: ast.expr | None) -> bool:
    if annotation is None:
        return False
    held = unquoted(contract_of(annotation)[1])
    if named(held, ("object",)):
        message = "a `before` validator gets the input as JSON holds it, which is written `Any`, not `object`"
        raise any_instead(held, message)
    return named(held, ("Any",))


def written_type(annotation: ast.expr) -> set[str]:
    plain = expand(copied(unquoted(contract_of(annotation)[1])))[0]
    return {"str" if named(m, ("EmailStr",)) else tree_text(m) for m in annotation_members(plain)}


def check_input(item: ast.FunctionDef, value: ast.arg, fields: list[FieldDecl]) -> None:
    if value.annotation is None:
        fix = Fix(ANY_FIX, Applicability.UNSAFE, (written_after(value, ": Any"),), ANY_NEEDS)
        message = f"`{value.arg}` is the value before pydantic reads it, which is written `Any`"
        raise error_at(value, Code.INVALID_TYPE_FORM, message, fix)
    held, own = contract_of(value.annotation)[1], written_type(value.annotation)
    other = next((f for f in fields if written_type(f.annotation) != own), None)
    if other is None:
        return
    message = (
        "a `before` validator gets the value before pydantic reads it, which may be any JSON value and not only "
        f"`{tree_text(held)}`, and `{other.name}` holds `{tree_text(other.annotation)}`"
    )
    edits = [replaced(held, "Any")]
    if item.returns is not None and not named(item.returns, ("Any",)):
        edits.append(replaced(item.returns, "Any"))
    raise error_at(held, Code.INVALID_TYPE_FORM, message, Fix(ANY_FIX, Applicability.UNSAFE, tuple(edits), ANY_NEEDS))


def tests_kind(body: ast.Lambda) -> bool:
    param = body.args.args[0].arg if body.args.args else ""
    return any(
        isinstance(n, ast.Call) and named(n.func, ("isinstance",)) and n.args and named(n.args[0], (param,))
        for n in walk(body.body)
    )


def class_method(text: str, at: ast.AST) -> ast.FunctionDef:
    made = parsed(text, at, ast.FunctionDef)
    made.decorator_list = [loaded("classmethod", at)]
    return made


def called_text(item: ast.FunctionDef, given: str) -> str:
    call = f"cls.{item.name}({given})"
    made = not lends_result(item) and named(item.returns, ("Any", JSON))
    return call if made else f"ttw__native_model_output({call})"


def any_method(item: ast.FunctionDef) -> ast.FunctionDef | None:
    if named(item.returns, ("Any",)) and not lends_result(item):
        return None
    params = [f"{p.arg}: {tree_text(p.annotation)}" for p in item.args.args[1:] if p.annotation is not None]
    given = ", ".join(p.arg for p in item.args.args[1:])
    head = f"def {ANY_METHOD}{item.name}(cls, {', '.join(params)}) -> {JSON}:"
    return class_method(f"{head}\n    return {called_text(item, given)}", item)


def typed_outside(f: FieldDecl, typed: Validator) -> CompileError:
    message = f"another `before` validator of `{f.name}` takes `Any`, so one that pydantic runs before it does too"
    taken = typed.node.args.args[1].annotation
    if typed.node.name.startswith(HOOK) or taken is None:
        advice = help_only("give `BeforeValidator` a function whose parameter is `Any`")
        return error_at(f.node, Code.INVALID_TYPE_FORM, message, advice)
    return any_instead(taken, message)


def check_order(decl: ModelDecl) -> None:
    for f in decl.fields:
        seen: Validator | None = None
        for v in validators_of(decl, f.name, "before"):
            if v.raw and seen is not None:
                raise typed_outside(f, seen)
            seen = seen if v.raw else v


def takes_dict(annotation: ast.expr) -> bool:
    if named(annotation, ("dict",)):
        return True
    parts = subscripts(annotation) if isinstance(annotation, ast.Subscript) else []
    pair = generic_name(annotation) == "dict" and len(parts) == 2
    return pair and named(parts[0], ("str",)) and named(parts[1], ("Any",))


def check_before(item: ast.FunctionDef) -> None:
    a = item.args
    if len(a.args) != 2 or a.vararg or a.kwonlyargs or a.kwarg or a.defaults:
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, f"{BEFORE_SHAPE}, and typethon gives it no `info`")
    data = a.args[1]
    if data.annotation is None:
        fix = Fix(ANY_FIX, Applicability.UNSAFE, (written_after(data, ": Any"),), ANY_NEEDS)
        message = f"`{data.arg}` is the JSON value the model is read from, which is written `Any`"
        raise error_at(data, Code.INVALID_TYPE_FORM, message, fix)
    if not takes_any(data.annotation) and not takes_dict(contract_of(data.annotation)[1]):
        message = f"`{data.arg}` is the JSON value the model is read from, which is `Any` or a `dict[str, Any]`"
        raise any_instead(contract_of(data.annotation)[1], message)


def before_names(decl: ModelDecl) -> list[str]:
    return [f"{BEFORE}{k}" for k in range(len(decl.before_models))]


def before_text(name: str, item: ast.FunctionDef) -> str:
    annotation = item.args.args[1].annotation
    assert annotation is not None
    mode, held = contract_of(annotation)
    if takes_any(held):
        given = f"{mode}[{JSON}]" if mode == INOUT else JSON
        value = "value" if mode in (None, INOUT) else "ttw__native_copy(value)"
        return f"def {name}(cls, value: {given}) -> {JSON}:\n    return {called_text(item, value)}"
    lines = [
        f"def {name}(cls, value: {JSON}) -> {JSON}:",
        "    if not isinstance(value, dict):",
        "        return ttw__native_copy(value)",
        f"    _taken: dict[str, {JSON}] = ttw__native_copy(value)",
        f"    return {called_text(item, '_taken')}",
    ]
    return "\n".join(lines)


def before_methods(decl: ModelDecl) -> list[ast.FunctionDef]:
    return [
        class_method(before_text(name, m), m) for name, m in zip(before_names(decl), decl.before_models, strict=True)
    ]


def check_before_models(decl: ModelDecl) -> None:
    if decl.before_models and vars(decl.node).get(DATACLASS_MODEL):
        message = (
            "a `before` model validator of a pydantic dataclass gets an `ArgsKwargs` object where the class is called, "
            "which is no JSON value"
        )
        fix = help_only("write the class as a `BaseModel`")
        raise error_at(decl.before_models[0], Code.INVALID_CLASS_DEFINITION, message, fix)


def argument(e: ast.expr) -> ast.expr:
    if is_none(e):
        return e
    made = called(INPUT, [e], e)
    write_as(made, e)
    return made


def as_validated(node: ast.Call, decl: ModelDecl) -> Fix | None:
    if node.args or any(kw.arg is None for kw in node.keywords):
        return None
    display = ", ".join(f"{kw.arg!r}: {source_text(kw.value)}" for kw in node.keywords)
    text = f"{source_text(node.func)}.model_validate({{{display}}})"
    return Fix("read the model from a dict", Applicability.UNSAFE, (replaced(node, text),))


def check_tagged(node: ast.Call, decl: ModelDecl) -> None:
    for f in decl.fields:
        if f.discriminator is not None and raw_validators(decl, f.name):
            message = f"`{f.name}` is told apart by `{f.discriminator}` after its `before` validator, so a dict is read"
            raise error_at(node, Code.INVALID_ARGUMENTS, message, as_validated(node, decl))


def default_argument(decl: ModelDecl, f: FieldDecl, filled: ast.expr, at: ast.AST) -> ast.expr:
    if not raw_validators(decl, f.name) or is_none(filled):
        return filled
    if not checks_default(decl, f):
        return placed(ast.Constant(None), at)
    return called(OUTPUT, [filled], filled)


def field_argument(e: ast.expr, decl: ModelDecl, f: FieldDecl) -> ast.expr | None:
    return argument(e) if raw_validators(decl, f.name) else None


def through_json(node: ast.Call, decl: ModelDecl) -> ast.expr:
    given = [*node.args, *(kw.value for kw in node.keywords)]
    if decl.root and given:
        return validated(node, decl.name, [argument(given[0])])
    keys: list[ast.expr | None] = [placed(ast.Constant(kw.arg), kw.value) for kw in node.keywords]
    values = [argument(kw.value) for kw in node.keywords]
    return validated(node, decl.name, [placed(ast.Dict(keys, values), node)])


def json_text(site: Site, t: Type) -> str | None:
    if isinstance(t, OpaqueT):
        return JSON_TEXTS.get(show(t))
    if isinstance(t, EnumT):
        return "{}.value"
    if isinstance(t, ClassT) and site.maker(t.name.partition("[")[0]) is not None:
        return '{}.model_dump(mode="json")'
    return "list({})" if isinstance(t, SetT) or parted(t) else None


def json_fix(value: ast.expr, text: str | None) -> Fix:
    if text is None:
        return help_only("give it dict, list, str, int, float, bool and None values")
    shown = source_text(value)
    whole = isinstance(value, ast.Name | ast.Attribute | ast.Call | ast.Subscript) or not text.startswith("{}")
    edit = replaced(value, text.format(shown if whole else f"({shown})"))
    return Fix("write its JSON value", Applicability.UNSAFE, (edit,))


def one_value(site: Site, e: ast.Call) -> Type:
    [value] = e.args
    shape = JSONV if isinstance(value, ast.Dict | ast.List) else None
    site.arguments[e] = [value]
    [t] = site.args(e, [(shape, Mode.READ)], "a `before` validator")
    return t


def given_output(site: Site, e: ast.Call, expected: Type | None) -> Type:
    one_value(site, e)
    site.derive(e, TO_ANY)
    return JSONV


def given_input(site: Site, e: ast.Call, expected: Type | None) -> Type:
    [value], t = e.args, one_value(site, e)
    if not json_native(t):
        message = f"a `before` validator gets this as `Any`, a JSON value, and {show(t)} is none"
        raise error_at(value, Code.INVALID_ARGUMENT_TYPE, message, json_fix(value, json_text(site, t)))
    site.derive(e, TO_ANY)
    return JSONV


def read_check(site: Site, e: ast.Call, expected: Type | None) -> Type:
    value, target, where, wanted = e.args
    site.arguments[e] = [value, where, wanted]
    site.args(e, [(JSONV, Mode.READ), (STR, Mode.READ), (BOOL, Mode.READ)], "a `before` validator")
    site.derive(e, READ)
    return site.annotation(target)


def read_field(call: DerivedCall) -> CText:
    t = call.result
    ct, name = ctype(t), f"tt_model_read_{checked_name(t)}"
    text = (
        f"static {ct} {name}({ctype(JSONV)} *v, tt_str *where, bool wanted, int line) {{ "
        f"{ct} r = {zero(t)}; if (!wanted) return r; tt_json_doc doc = {{0}}; tt_errors e = {{0}}; "
        "e.json_mode = e.held = e.kept = true; e.objects = v->f_$objects; e.line = line; "
        "tt_loc at = {NULL, where->ptr, where->len}; const tt_loc *loc = where->len ? &at : NULL; "
        "tt_json *node = tt_json_of_tree(&v->f_$tree, &doc); "
        f"if (!tt_unwinding) {{ {read_into(t, None, 'node, &r, &e, loc')} }} "
        "if (!tt_unwinding && e.count) tt_model_note(&e); tt_errors_drop(&e); tt_json_free(&doc); return r; }"
    )
    return CText(f"{name}({', '.join([*call.args, str(call.line)])})", (text,), asks=(JsonUse(read=(t,)),))

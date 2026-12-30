import ast
from collections.abc import Container
from dataclasses import replace
from typing import TypeVar

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.libraries.json.crossing import HANDLERS, flag_of, flag_words, pydantic_version
from typethon.libraries.json.support import MODELS
from typethon.libraries.pydantic.checks import (
    KEY,
    chain_lines,
    counts_good,
    email_lines,
    error_call,
    given_text,
    item_lines,
    names_email,
    strip_lines,
    where_text,
)
from typethon.libraries.pydantic.details import NATIVES as DETAILS
from typethon.libraries.pydantic.details import (
    NOTES_APART,
    caught_context,
    nested_errors,
    nested_handler,
)
from typethon.libraries.pydantic.extra import EXTRA_FIELD, allows, extra_entry, extra_parameter, extra_store
from typethon.libraries.pydantic.fields import (
    ASSIGN_SETTER,
    DATACLASS_MODEL,
    DEFAULT,
    POST_INIT,
    READY,
    SERIALIZE,
    UNCHANGING,
    FieldDecl,
    ModelDecl,
    Validator,
    after_validators,
    checked_later,
    checks_default,
    core_of,
    kind_of,
    raw_validators,
    served_by,
    stage_of,
    typed_validators,
)
from typethon.middle.function_names import WRITTEN_AS
from typethon.middle.natives import Native, indented
from typethon.middle.special import NOTED
from typethon.middle.types import BOOL, INT, STR
from typethon.syntax.annotation_parts import generic_name, immutable, parameter_type, subscripts
from typethon.syntax.astutil import placed, relocated, tree_text
from typethon.syntax.calls import empty_set
from typethon.syntax.contracts import OWN, mode_of
from typethon.syntax.expressions import named
from typethon.syntax.made_names import made_name
from typethon.syntax.made_names import parsed as parsed_module
from typethon.syntax.new_nodes import called, called_method
from typethon.syntax.scopes import hide_locals
from typethon.syntax.statements import replaced_in
from typethon.syntax.walk import Transformer
from typethon.validate.class_shape import members

HELPER_ERROR = """
def _model_line(loc: str, message: str, kind: str, shown: str, given: str) -> str:
    raw = shown.encode()
    ends = raw[:25].decode("utf-8", "ignore") + "..." + raw[-24:].decode("utf-8", "ignore") if len(raw) > 50 else shown
    head = loc + "\\n  " if loc != "" else "  "
    return head + message + " [type=" + kind + ", input_value=" + ends + ", input_type=" + given


def _model_error(loc: str, message: str, kind: str, shown: str, given: str) -> str:
    tail = "]\\n    For further information visit https://errors.pydantic.dev/VERSION/v/" + kind
    return _model_line(loc, message, kind, shown, given) + tail


def _model_custom(loc: str, message: str, kind: str, shown: str, given: str) -> str:
    return _model_line(loc, message, kind, shown, given) + "]"
"""
HELPER_FAILED = """
def _model_failed(title: str, errors: list[str]) -> None:
    count = len(errors)
    plural = "" if count == 1 else "s"
    raise ValidationError(str(count) + " validation error" + plural + " for " + title + "\\n" + "\\n".join(errors))
"""
HELPER_UNEVEN = """
def _model_uneven(value: float, step: float) -> bool:
    times = abs(value / step)
    whole = float(int(times + 0.5)) if times < 2.0**52 else times
    return abs(abs(value) - whole * abs(step)) > 1e-9
"""
GIVEN = "$model_given"
ORDER = "$model_order"
FILL_FIELD, FILL_GIVEN = "$model_with_", "$model_updated"
NATIVES = {
    "model_matches": (Native((INT, STR), BOOL, "tt_model_matches"),),
    "model_notes": (Native((), STR, "tt_model_notes", (MODELS,)),),
    "model_trim": (Native((STR,), STR, "tt_trimmed"),),
    **DETAILS,
}
SET_FIELD = "$model_set"
S = TypeVar("S", bound=ast.stmt)


def support(text: str, at: ast.AST) -> list[ast.stmt]:
    tree = parsed_module(text)
    hide_locals(tree)
    return [relocated(node, at) for node in tree.body]


def helper_functions(at: ast.AST) -> list[ast.stmt]:
    return support((HELPER_ERROR + HELPER_FAILED + HELPER_UNEVEN).replace("VERSION", pydantic_version()), at)


def validated(node: ast.Call, name: str, parts: list[ast.expr]) -> ast.expr:
    merged = parts[0]
    for part in parts[1:]:
        merged = called("$json_merge", [merged, part, placed(ast.Constant(name), node)], node)
    return called_method(node.func, "model_validate", [merged], node)


def validator_call(owner: str, v: Validator, f: FieldDecl, value: str) -> str:
    given = [value, *(part for name in v.reads for part in (f"_ok_{name}", f"self.{name}"))]
    return f"{owner}.{v.name}({', '.join([*given, *([repr(f.name)] if v.named else [])])})"


def validated_field(owner: str, v: Validator, f: FieldDecl) -> str:
    return f"self.{f.name} = {validator_call(owner, v, f, f'self.{f.name}')}"


def validator_lines(assigned: str, f: FieldDecl, mark: str, shown: str) -> list[str]:
    lines = [f"if len(_errors) == {mark}:", "    try:", f"        {assigned}"]
    if f.detailed:
        lines += [f"    {nested_handler()}", f"        _errors.extend({nested_errors(where_text(f))})"]
    for exception, prefix, kind in HANDLERS:
        message = f"{prefix!r} + str(_caught)"
        lines += [f"    except {exception} as _caught:", f"        {error_call(f, kind, message, shown)}"]
    return lines


def after_lines(decl: ModelDecl, v: Validator, f: FieldDecl, mark: str, shown: str) -> list[str]:
    if v.later is None:
        return validator_lines(validated_field(decl.name, v, f), f, mark, shown)
    if v.later.pattern is None:
        return unless_failed(mark, chain_lines(checked_later(f, v.later), shown))
    held = checked_later(replace(f, given=None), v.later)
    return unless_failed(mark, chain_lines(held, f"repr(self.{f.name})"))


def wants_strip(decl: ModelDecl, f: FieldDecl) -> bool:
    return decl.config.str_strip_whitespace or f.strip


def changes(decl: ModelDecl, f: FieldDecl) -> bool:
    stripped = wants_strip(decl, f) and bool(strip_lines(f))
    return stripped or any(f.name in v.fields for v in decl.validators)


def is_checked(decl: ModelDecl, f: FieldDecl) -> bool:
    return (
        bool(f.limits or f.config_limits)
        or f.pattern is not None
        or names_email(f)
        or bool(f.inner)
        or changes(decl, f)
    )


def keeps_default(decl: ModelDecl, f: FieldDecl) -> bool:
    return f.filled is not None and not checks_default(decl, f) and is_checked(decl, f)


def needs_given(decl: ModelDecl) -> bool:
    return bool(decl.model_validators) or decl.tracked or any(keeps_default(decl, f) for f in decl.fields)


def takes_keys(decl: ModelDecl, f: FieldDecl) -> bool:
    named = decl.config.populate_by_name and f.alias not in (None, f.name)
    return (named or bool(f.choices)) and (bool(decl.model_validators) or is_checked(decl, f))


def key_keywords(decl: ModelDecl, f: FieldDecl, kw: ast.keyword) -> list[ast.keyword]:
    if not takes_keys(decl, f):
        return []
    return [placed(ast.keyword(KEY + f.name, placed(ast.Constant(kw.arg), kw)), kw)]


def order_keywords(decl: ModelDecl, node: ast.Call) -> list[ast.keyword]:
    if not decl.model_validators:
        return []
    names = ",".join(kw.arg for kw in node.keywords if kw.arg is not None and not kw.arg.startswith("$"))
    return [placed(ast.keyword(ORDER, placed(ast.Constant(names), node)), node)]


def key_parameters(decl: ModelDecl) -> list[str]:
    return [f"{KEY}{f.name}: str = {f.alias or f.name!r}" for f in decl.fields if f.keyed]


def unless_failed(mark: str, lines: list[str]) -> list[str]:
    return [f"if len(_errors) == {mark}:", *indented(lines)]


def raw_input(v: Validator, stage: str) -> str:
    annotation = v.node.args.args[1].annotation
    return f"ttw__native_copy({stage})" if annotation is not None and mode_of(annotation) == OWN else stage


def raw_lines(decl: ModelDecl, f: FieldDecl, index: int, source: str) -> list[str]:
    raws, mark, stage = raw_validators(decl, f.name), f"_mark{index}", f"_raw{index}_"
    inputs = [replace(f, given=f"ttw__native_json_kind({stage}{k}.ttw__tree)") for k in range(len(raws) + 1)]
    shown = [f"ttw__native_json_shown({stage}{k}.ttw__tree)" for k in range(len(raws) + 1)]
    kept, last, note = tree_text(f.annotation), len(raws), f"_note{index}"
    lines = [f"{stage}0: JsonValue = {source}"]
    lines += [f'{stage}{k}: JsonValue = ttw__json_held("null")' for k in range(1, last + 1)]
    lines += [f"_given{index} = {shown[0]}"] if decl.model_validators else []
    lines.append(f"{mark} = len(_errors)")
    for k, v in enumerate(raws):
        assigned = f"{stage}{k + 1} = {validator_call(decl.name, v, f, raw_input(v, f'{stage}{k}'))}"
        lines += validator_lines(assigned, inputs[k], mark, shown[k])
    read = f"ttw__native_model_read({stage}{last}, {kept}, {where_text(f)}, len(_errors) == {mark})"
    lines += [f"_value{index}: {kept} = {read}", f"self.{f.name} = _value{index}"]
    lines += [f"{note} = ttw__native_model_notes()", f'if {note} != "":']
    lines.append(f'    _errors.extend({note}.split("{NOTES_APART}"))')
    for v in typed_validators(decl, f.name):
        lines += validator_lines(validated_field(decl.name, v, f), inputs[last], mark, shown[last])
    strip = strip_lines(f) if wants_strip(decl, f) else []
    for checks in filter(None, (strip, chain_lines(inputs[last], shown[last]))):
        lines += unless_failed(mark, checks)
    for v in after_validators(decl, f.name):
        k = stage_of(decl, f.name, v)
        lines += after_lines(decl, v, inputs[k], mark, shown[k])
    return lines


def default_text(decl: ModelDecl, f: FieldDecl, filled: ast.expr) -> str:
    return tree_text(filled) if simple_default(f, filled) else f"{decl.name}.{DEFAULT}{f.name}()"


def raw_field_lines(decl: ModelDecl, f: FieldDecl, index: int) -> list[str]:
    lines = raw_lines(decl, f, index, f.name)
    if f.filled is None or not keeps_default(decl, f):
        return lines
    shown = [f'_given{index} = ""'] if decl.model_validators else []
    filled = ["else:", f"    self.{f.name} = {default_text(decl, f, f.filled)}"]
    return [*shown, f"if {was_marked(GIVEN, index)}:", *indented(lines), *filled]


def field_lines(decl: ModelDecl, f: FieldDecl, index: int) -> list[str]:
    before, after = typed_validators(decl, f.name), after_validators(decl, f.name)
    mine = [*before, *after]
    strip = strip_lines(f) if wants_strip(decl, f) else []
    mark, given, current = f"_mark{index}", f"_given{index}", f"repr(self.{f.name})"
    kept = bool(before or strip or len(after) > 1 or (after and decl.model_validators))
    raw = given if kept else current
    lines = [f"{given} = {current}"] if kept else []
    checked = [line for v in before for line in validator_lines(validated_field(decl.name, v, f), f, mark, raw)]
    if strip and before:
        checked.append(f"_inner{index} = {current}")
    emails, limits = (
        [*email_lines(f), *item_lines(f, mark)],
        chain_lines(f, (f"_inner{index}" if before else given) if strip else current),
    )
    ordered = bool(emails and (limits or counts_good(f)))
    checks = [*emails, *(unless_failed(mark, limits) if ordered and limits else limits)]
    checked += strip
    if checks:
        checked += unless_failed(mark, checks) if before else checks
    for v in after:
        checked += after_lines(decl, v, f, mark, raw)
    if not checked:
        return []
    return [*lines, *([f"{mark} = len(_errors)"] if mine or ordered else []), *checked]


def given_field_lines(decl: ModelDecl, f: FieldDecl, index: int) -> list[str]:
    if raw_validators(decl, f.name):
        return raw_field_lines(decl, f, index)
    lines = field_lines(decl, f, index)
    if not lines or not keeps_default(decl, f):
        return lines
    kept = [f'_given{index} = ""'] if decl.model_validators and changes(decl, f) else []
    return [*kept, f"if {was_marked(GIVEN, index)}:", *indented(lines)]


def noted_lines(decl: ModelDecl, f: FieldDecl, index: int) -> list[str]:
    lines = given_field_lines(decl, f, index)
    if not any(f.name in v.reads for v in decl.validators):
        return lines
    if not lines:
        return [f"_ok_{f.name} = True"]
    return [f"_was_{f.name} = len(_errors)", *lines, f"_ok_{f.name} = len(_errors) == _was_{f.name}"]


def given_lines(decl: ModelDecl) -> list[str]:
    lines = ["_shown: dict[str, str] = {}"]
    for i, f in enumerate(decl.fields):
        value = f"_given{i}" if changes(decl, f) else f"repr(self.{f.name})"
        key = KEY + f.name if f.keyed else repr(f.alias or f.name)
        lines += [f"if {was_marked(GIVEN, i)}:", f"    _shown[{key}] = repr({key}) + ': ' + {value}"]
    if allows(decl):
        lines.append(f"for _extra, _held in self.{EXTRA_FIELD}.items():")
        lines.append("    _shown[_extra] = repr(_extra) + ': ' + repr(_held)")
    return [*lines, f"_order: list[str] = [_key for _key in {ORDER}.split(',') if _key in _shown] or list(_shown)"]


def was_marked(base: str, index: int) -> str:
    word, bit = flag_of(base, index)
    return f"{word} & {bit} != 0"


def marking(index: int) -> str:
    word, bit = flag_of(SET_FIELD, index)
    return f"self.{word} |= {bit}"


def title_text(decl: ModelDecl) -> str:
    if decl.config.title is None and decl.type_vars:
        return "type(self).__name__"
    return repr(decl.config.title or decl.name)


def given_whole(decl: ModelDecl) -> tuple[list[str], str, str]:
    if not decl.root:
        return given_lines(decl), "'{' + ', '.join([_shown[_key] for _key in _order]) + '}'", "'dict'"
    f = decl.fields[0]
    shown = "_given0" if changes(decl, f) else f"repr(self.{f.name})"
    if f.filled is None:
        raw = bool(raw_validators(decl, f.name))
        return [], shown, "ttw__native_json_kind(_raw0_0.ttw__tree)" if raw else given_text(f)
    given = was_marked(GIVEN, 0)
    kind = f"{given_text(f)} if {given} else 'PydanticUndefinedType'"
    return [], f"{shown} if {given} else 'PydanticUndefined'", kind


def model_failure(decl: ModelDecl, method: ast.FunctionDef) -> ast.Try:
    title, (noted, shown, given) = title_text(decl), given_whole(decl)
    handlers = [f"{nested_handler()}\n    _model_failed({title}, {nested_errors(repr(''))})"] if decl.detailed else []
    for exception, prefix, kind in HANDLERS:
        message = f"{prefix!r} + str(_caught)"
        context = caught_context(decl.detailed)
        call = f"_model_failed({title}, [_model_error('', {message}, {kind!r}, {shown}, {given}{context})])"
        handlers.append("\n".join([f"except {exception} as _caught:", *indented([*noted, call])]))
    text = f"try:\n    self.{method.name}()\n" + "\n".join(handlers)
    return parsed(text, method, ast.Try)


def statements(lines: list[str], at: ast.AST) -> list[ast.stmt]:
    tree = parsed_module("\n".join(lines))
    return [relocated(s, at) for s in tree.body]


def field_parameter(decl: ModelDecl, f: FieldDecl) -> str:
    if raw_validators(decl, f.name):
        return f"{f.name}: own[JsonValue]"
    typed, default = f"{f.name}: {parameter_type(f.annotation, UNCHANGING)}", f.default
    value = default.operand if isinstance(default, ast.UnaryOp) else default
    if default is None or needs_given(decl) or not isinstance(value, ast.Constant) or not simple_default(f, value):
        return typed
    return f"{typed} = {tree_text(default)}"


def private_stores(decl: ModelDecl) -> list[ast.stmt]:
    stored: list[str] = []
    for p in decl.privates:
        if p.filled is not None:
            made = tree_text(p.filled) if decl.type_vars else default_text(decl, p, p.filled)
            stored.append(f"self.{p.name} = {made}")
    return statements(stored, decl.node)


def model_steps(decl: ModelDecl, checks: list[ast.stmt], raw: bool) -> list[ast.stmt]:
    privates = private_stores(decl)
    after: list[ast.stmt] = [model_failure(decl, m) for m in decl.model_validators]
    if not raw:
        return [*checks, *privates, *after]
    if not privates:
        return unchecked([*checks, *after], decl)
    shown = [f'_given{i} = ""' for i, f in enumerate(decl.fields) if after and changes(decl, f)]
    first = [*statements(shown, decl.node), *unchecked(checks, decl, last=False)]
    return [*first, *privates, *unchecked(after, decl)]


def init_function(decl: ModelDecl, raw: bool = False) -> ast.FunctionDef:
    decl = replace(decl, fields=[replace(f, keyed=takes_keys(decl, f)) for f in decl.fields])
    listed = [field_parameter(decl, f) for f in decl.fields]
    typed = [f for f in decl.fields if not raw_validators(decl, f.name)]
    raw = raw and len(typed) == len(decl.fields)
    listed += [extra_parameter()] if allows(decl) else []
    words = flag_words(GIVEN, len(decl.fields)) if needs_given(decl) else []
    given = [*(f"{word}: int = -1" for word in words), *key_parameters(decl)]
    given += [f'{ORDER}: str = ""'] if decl.model_validators else []
    params = ", ".join([*listed, *given, *(["$model_raw: bool = False"] if raw else [])])
    header = (
        f"def __init__(self, *, {params}) -> None:\n    pass" if params else "def __init__(self) -> None:\n    pass"
    )
    function = parsed(header, decl.node, ast.FunctionDef)
    stored = [f"self.{f.name} = {f.name}" for f in typed] or ["pass"]
    stored += [extra_store()] if allows(decl) else []
    marked = zip(flag_words(SET_FIELD, len(decl.fields)), words, strict=True) if decl.tracked else []
    stored += [f"self.{word} = {passed}" for word, passed in marked]
    body = statements(stored, decl.node)
    checks = [s for i, f in enumerate(decl.fields) for s in statements(noted_lines(decl, f, i), f.node)]
    if checks:
        checks = [*statements(["_errors: list[str] = []"], decl.node), *checks]
        checks += statements([f"if _errors:\n    _model_failed({title_text(decl)}, _errors)"], decl.node)
    function.body = [*body, *model_steps(decl, checks, raw)]
    return function


def unchecked(checks: list[ast.stmt], decl: ModelDecl, last: bool = True) -> list[ast.stmt]:
    if not checks:
        return []
    [guard] = statements(["if not $model_raw:\n    pass"], decl.node)
    assert isinstance(guard, ast.If)
    guard.body = checks
    if last and any(m.name == READY for m in decl.model_validators):
        guard.orelse = statements([f"self.{POST_INIT}(None)"], decl.node)
    return [guard]


def shown_functions(decl: ModelDecl) -> list[str]:
    fields, computed = [f.name for f in decl.fields if f.shown], [c.name for c in decl.computed if c.shown]
    dataclass = bool(vars(decl.node).get(DATACLASS_MODEL))

    def with_extras(separator: str) -> str:
        first, last = (", ".join(f"'{name}=' + repr(self.{name})" for name in names) for names in (fields, computed))
        extras = f"*[_extra + '=' + repr(_held) for _extra, _held in self.{EXTRA_FIELD}.items()]"
        return f"{separator!r}.join([{', '.join(part for part in (first, extras, last) if part)}])"

    def joined(separator: str) -> str:
        if allows(decl) and not dataclass:
            return with_extras(separator)
        names = enumerate([*fields, *computed])
        return " + ".join(f"{f'{separator if i else str()}{name}='!r} + repr(self.{name})" for i, name in names) or "''"

    title = "type(self).__name__" if decl.type_vars else repr(decl.name)
    shown = "repr(self)" if dataclass else joined(" ")
    return [
        f"def __str__(self) -> str:\n    return {shown}",
        f"def __repr__(self) -> str:\n    return {title} + '(' + {joined(', ')} + ')'",
    ]


def written_shown(decl: ModelDecl) -> list[str]:
    plain, full = shown_functions(decl)
    if "__repr__" in members(decl.node):
        full = ""
    elif "__repr__" in decl.methods and not vars(decl.node).get(DATACLASS_MODEL):
        full = "def __repr__(self) -> str:\n    return super().__repr__()"
    return [text for text in ("" if "__str__" in decl.methods else plain, full) if text]


class NewValue(Transformer):
    def __init__(self, name: str) -> None:
        self.name = name

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if node.attr == self.name and named(node.value, ("self",)):
            return placed(ast.Name("_new", node.ctx), node)
        return node


def setter_head(f: FieldDecl) -> str:
    return f"def {ASSIGN_SETTER}{f.name}(self: inout[Self], value: {parameter_type(f.annotation, UNCHANGING)}) -> None:"


def setter_function(decl: ModelDecl, f: FieldDecl, index: int) -> ast.FunctionDef:
    title = decl.config.title or decl.name
    reads = dict.fromkeys(name for v in decl.validators if f.name in v.fields for name in v.reads)
    checks = [f"_ok_{name} = True" for name in reads]
    assigned, raw = replace(f, alias=None, choices=()), bool(raw_validators(decl, f.name))
    source = "ttw__native_model_output(value)"
    checks += raw_lines(decl, assigned, index, source) if raw else field_lines(decl, assigned, index)
    body = [*([] if raw else [f"_new: {tree_text(f.annotation)} = value"]), "_errors: list[str] = []", *checks]
    body += ["if _errors:", f"    _model_failed({title!r}, _errors)"]
    function = parsed("\n".join([setter_head(f), *indented(body)]), decl.node, ast.FunctionDef)
    function.body = replaced_in(function.body, NewValue(f.name))
    function.body += statements([f"self.{f.name} = _new", *seen_lines(decl, index)], decl.node)
    return function


def seen_lines(decl: ModelDecl, index: int) -> list[str]:
    return [marking(index)] if decl.tracked else []


def marking_setters(decl: ModelDecl, f: FieldDecl, index: int) -> list[ast.FunctionDef]:
    seen = indented(seen_lines(decl, index))
    setter = [setter_head(f), f"    self.{f.name} = value", *seen]
    note = [f"def {NOTED}{f.name}(self: inout[Self]) -> None:", *seen]
    return [parsed("\n".join(lines), decl.node, ast.FunctionDef) for lines in (setter, note)]


def setter_functions(decl: ModelDecl, assigned: Container[str]) -> list[ast.FunctionDef]:
    if not decl.config.validate_assignment:
        marked = [(i, f) for i, f in enumerate(decl.fields) if decl.tracked and f.name in assigned]
        return [function for i, f in marked for function in marking_setters(decl, f, i)]
    rechecked = [*decl.before_models, *(m for m in decl.model_validators if m.name != READY)]
    if rechecked:
        message = (
            "`validate_assignment` runs the `model_validator` again after each assignment, which typethon does not"
        )
        fix = help_only("check one field in a `field_validator`, or build a new model in place of the assignment")
        raise error_at(rechecked[0], Code.INVALID_CLASS_DEFINITION, message, fix)
    return [setter_function(decl, f, i) for i, f in enumerate(decl.fields)]


def default_functions(decl: ModelDecl) -> list[str]:
    texts: list[str] = []
    for f in [*decl.fields, *decl.privates]:
        if f.filled is not None and not simple_default(f, f.filled):
            decl.built_defaults.append(f.name)
            head = f"@staticmethod\ndef {DEFAULT}{f.name}() -> {tree_text(f.annotation)}:"
            texts.append(f"{head}\n    return {tree_text(f.filled)}")
    return texts


def serializer_functions(decl: ModelDecl) -> list[str]:
    texts: list[str] = []
    for s in served_by(decl):
        assert s.node.returns is not None
        given = f"self.{s.field}" if s.field else ""
        head = f"def {SERIALIZE}{s.field}(self) -> {tree_text(s.node.returns)}:"
        texts.append(f"{head}\n    return self.{s.name}({given})")
    return texts


def fields_set_text(decl: ModelDecl) -> str:
    lines = ["@property", "def model_fields_set(self) -> set[str]:", "    found: set[str] = set()"]
    for i, f in enumerate(decl.fields):
        lines += [f"    if self.{was_marked(SET_FIELD, i)}:", f"        found.add({f.name!r})"]
    lines += ["    for _key in self.model_extra:", "        found.add(_key)"] if allows(decl) else []
    return "\n".join([*lines, "    return found"])


def update_lines(decl: ModelDecl) -> list[str]:
    lines: list[str] = []
    for i, f in enumerate(decl.fields):
        lines += [f"    if {f.name!r} in update:", f"        _value{i}: {tree_text(f.annotation)} = update[{f.name!r}]"]
        lines.append(f"        self.{f.name} = _value{i}")
        if decl.tracked:
            lines.append(f"        {marking(i)}")
    return lines


def updated_extras(decl: ModelDecl) -> list[str]:
    if not allows(decl):
        return []
    unknown = " and ".join(f"_key != {f.name!r}" for f in decl.fields) or "True"
    stored = f"{extra_entry('_key')} = update[_key]"
    return ["    for _key in update.keys():", f"        if {unknown}:", f"            {stored}"]


def extra_updates(decl: ModelDecl, keys: set[str]) -> list[ast.FunctionDef]:
    texts = [
        f"def {FILL_FIELD}{key}(self: own[Self], value: own[JsonValue]) -> Self:\n"
        f"    {extra_entry(repr(key))} = value\n    return self"
        for key in sorted(keys)
        if allows(decl) and key.isidentifier()
    ]
    return [parsed(text, decl.node, ast.FunctionDef) for text in texts]


def updated_text(decl: ModelDecl) -> str:
    head = f"def {FILL_GIVEN}(self: own[Self], update: JsonValue) -> Self:"
    return "\n".join([head, *update_lines(decl), *updated_extras(decl), "    return self"])


def sqlmodel_update_text(decl: ModelDecl) -> str:
    head = "def sqlmodel_update(self: inout[Self], update: JsonValue) -> None:"
    return "\n".join([head, *update_lines(decl), "    pass"])


def dump_mode(json_only: bool) -> str:
    return 'mode: Literal["json"]' if json_only else 'mode: Literal["json", "python"] = "python"'


def json_functions(decl: ModelDecl, used: set[str], diverges: bool) -> list[str]:
    mode = dump_mode(diverges)
    texts: list[str] = []
    if "model_dump" in used:
        texts.append(DUMP_MODEL.replace("MODE", mode).replace("PYTHON", "" if diverges else PYTHON_FLAG))
    if "model_validate" in used:
        texts.append(VALIDATE_MODEL)
    if FILL_GIVEN in used:
        texts.append(updated_text(decl))
    if "sqlmodel_update" in used:
        texts.append(sqlmodel_update_text(decl))
    return texts


def scalar_container(annotation: ast.expr) -> bool:
    core, _ = core_of(annotation)
    return (
        isinstance(core, ast.Subscript)
        and generic_name(core) in ("list", "set", "dict")
        and all(immutable(p, UNCHANGING) for p in subscripts(core))
    )


def shares(f: FieldDecl, mutated: Container[str]) -> bool:
    return not immutable(f.annotation, UNCHANGING) and not (scalar_container(f.annotation) and f.name not in mutated)


def method_functions(
    decl: ModelDecl, used: set[str], updates: set[str], diverges: bool, mutated: Container[str]
) -> list[ast.FunctionDef]:
    texts = [
        *written_shown(decl),
        *default_functions(decl),
        *serializer_functions(decl),
        *json_functions(decl, used, diverges),
    ]
    if "model_fields_set" in used and decl.tracked:
        texts.append(fields_set_text(decl))
    if used & {"model_copy", "copy"}:
        decl.shares = tuple(f.name for f in decl.fields if shares(f, mutated))
    if "model_copy" in used:
        texts.append(MODEL_COPY)
    for i, f in enumerate(decl.fields):
        if f.name in updates:
            value = parameter_type(f.annotation, UNCHANGING)
            head = f"def {FILL_FIELD}{f.name}(self: own[Self], value: {value}) -> Self:"
            seen = f"    {marking(i)}\n" if decl.tracked else ""
            texts.append(f"{head}\n    self.{f.name} = value\n{seen}    return self")
    if "model_dump_json" in used:
        texts.append(DUMP_JSON)
    if "model_validate_json" in used:
        texts += [VALIDATE_JSON, VALIDATE_JSON.replace("model_validate_json(text: str)", f"{READS_BYTES}(text: bytes)")]
    made = [parsed(text, decl.node, ast.FunctionDef) for text in texts]
    for method in [m for m in made if m.name == made_name(READS_BYTES)]:
        vars(method)[WRITTEN_AS] = "model_validate_json"
    return made


def parsed(text: str, at: ast.AST, kind: type[S]) -> S:
    [node] = statements([text], at)
    assert isinstance(node, kind)
    return node


def simple_default(f: FieldDecl, e: ast.expr) -> bool:
    core, optional = core_of(f.annotation)
    kind = kind_of(core)
    if isinstance(e, ast.Constant) and e.value is None:
        return optional
    if isinstance(e, ast.Constant):
        return kind == type(e.value).__name__
    empty = (isinstance(e, ast.List) and not e.elts) or (isinstance(e, ast.Dict) and not e.keys) or empty_set(e)
    return empty and kind in ("list", "dict", "set")


DUMP_FLAGS = """    flags = (0 if by_alias else 1) + (2 if exclude_none else 0)
    flags += (4 if exclude_defaults else 0) + (8 if exclude_unset else 0)
"""
DUMP_EXTRAS = (
    "    flags += (32 if round_trip or exclude_computed_fields else 0)\n    flags += model_spec * 4294967296\n"
)
EXTRA_PARAMS = "    round_trip: bool = False,\n    exclude_computed_fields: bool = False,\n    model_spec: int = 0,\n"
PYTHON_FLAG = """    if mode == "python":
        flags += 16
"""
MODEL_COPY = """def model_copy(self, *, deep: bool = False) -> Self:
    if deep:
        return copy.deepcopy(self)
    return ttw__native_copy(self)"""
DUMP_JSON = (
    """def model_dump_json(
    self,
    *,
    by_alias: bool = False,
    exclude_none: bool = False,
    exclude_defaults: bool = False,
    exclude_unset: bool = False,
"""
    + EXTRA_PARAMS
    + """    indent: int | None = None,
) -> str:
"""
    + DUMP_FLAGS
    + DUMP_EXTRAS
    + """    if indent is None:
        return ttw__native_model_dumps(self, flags, -1)
    return ttw__native_model_dumps(self, flags, indent)"""
)
VALIDATE_JSON = """@staticmethod
def model_validate_json(text: str) -> Self:
    try:
        return ttw__native_model_loads(text, Self)
    except ValueError as _caught:
        raise ValidationError(str(_caught)) from None"""
VALIDATE_MODEL = """@staticmethod
def model_validate(value: JsonValue) -> Self:
    try:
        return ttw__native_model_loads(value, Self)
    except ValueError as _caught:
        raise ValidationError(str(_caught)) from None"""
READS_BYTES = "ttw__model_validate_bytes"
DUMP_MODEL = (
    """def model_dump(
    self,
    *,
    MODE,
    by_alias: bool = False,
    exclude_none: bool = False,
    exclude_defaults: bool = False,
    exclude_unset: bool = False,
"""
    + EXTRA_PARAMS
    + """) -> JsonValue:
"""
    + DUMP_FLAGS
    + DUMP_EXTRAS
    + """PYTHON    return ttw__json_held(ttw__native_model_dumps(self, flags, -1))"""
)

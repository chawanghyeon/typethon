import ast
from collections.abc import Iterable
from dataclasses import replace
from decimal import Decimal

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.libraries.pydantic.details import error_context, item_loc, reason_context
from typethon.libraries.pydantic.fields import (
    COUNTED,
    FieldDecl,
    ModelDecl,
    core_of,
    decimal_text,
    kind_of,
    later_in,
    type_name,
)
from typethon.libraries.pydantic.limits import DIGIT_KEYS, ENDLESS, ZONED
from typethon.libraries.re.regex_compile import Regex, compile_regex
from typethon.middle.natives import indented
from typethon.syntax.annotation_parts import generic_name
from typethon.syntax.astutil import tree_text
from typethon.syntax.walk import walk

NUMBER_ORDER = (
    ("le", "not {} <= {}", "less_than_equal", "Input should be less than or equal to"),
    ("lt", "not {} < {}", "less_than", "Input should be less than"),
    ("ge", "not {} >= {}", "greater_than_equal", "Input should be greater than or equal to"),
    ("gt", "not {} > {}", "greater_than", "Input should be greater than"),
)


CHECK_ADVICE = "check the value in a `field_validator`"


LENGTH_KEYS = ("min_length", "max_length")


KEY = "$model_key_"


def given_text(f: FieldDecl) -> str:
    if f.given is not None:
        return f.given
    core, optional = core_of(f.annotation)
    name = type_name(core)
    if name is None or name == "Literal":
        return f"type(self.{f.name}).__name__"
    return f"('NoneType' if self.{f.name} is None else {name!r})" if optional else repr(name)


def where_text(f: FieldDecl) -> str:
    if f.keyed:
        return KEY + f.name
    return repr("" if f.root else f.alias or f.name)


def error_call(f: FieldDecl, kind: str, message: str, shown: str) -> str:
    context = error_context(effective(f), kind)
    return f"_errors.append(_model_error({where_text(f)}, {message}, {kind!r}, {shown}, {given_text(f)}{context}))"


def plural(count: int | float) -> str:
    return "" if count == 1 else "s"


def sized_checks(f: FieldDecl, kind: str) -> list[tuple[str, str, str]]:
    value, checks = f"self.{f.name}", []
    what = "Value" if f.later else COUNTED.get(kind, "")
    for key, operator, words, error in (
        ("min_length", "<", "least", "too_short"),
        ("max_length", ">", "most", "too_long"),
    ):
        if key not in f.limits:
            continue
        limit = f.limits[key]
        if kind == "str" and not f.later:
            message = repr(f"String should have at {words} {limit} character{plural(limit)}")
            checks.append((f"len({value}) {operator} {limit!r}", f"string_{error}", message))
        else:
            head = f"{what} should have at {words} {limit} item{plural(limit)} after validation, not "
            stops_early = kind in ("set", "dict") and key == "max_length" and not f.later
            message = repr(head + "more") if stops_early else f"{head!r} + str(len({value}))"
            checks.append((f"len({value}) {operator} {limit!r}", error, message))
    return checks


def uneven(value: str, step: int | float, kind: str) -> str:
    if kind == "float":
        return f"_model_uneven({value}, {float(step)!r})"
    if kind == "Decimal" and isinstance(step, float):
        return f"{value} % Decimal({step!r}) != 0"
    return f"{value} % {step!r} != 0"


def float_text(limit: float) -> str:
    text = format(Decimal(repr(limit)), "f")
    return text.rstrip("0").rstrip(".") if "." in text else text


def limit_text(limit: int | float, kind: str) -> str:
    if kind == "Decimal":
        return decimal_text(limit)
    return float_text(float(limit)) if kind == "float" else str(limit)


def number_checks(f: FieldDecl, kind: str) -> list[tuple[str, str, str]]:
    value, checks = f"self.{f.name}", []
    if kind == "float" and ENDLESS in f.limits:
        checks.append((f"{value} - {value} != 0.0", "finite_number", repr("Input should be a finite number")))
    if "multiple_of" in f.limits:
        step = f.limits["multiple_of"]
        message = repr(f"Input should be a multiple of {limit_text(step, kind)}")
        checks.append((uneven(value, step, kind), "multiple_of", message))
    for key, fails, error, words in NUMBER_ORDER:
        if key in f.limits:
            limit = f.limits[key]
            test = fails.format(value, repr(float(limit) if kind == "float" else limit))
            checks.append((test, error, repr(f"{words} {limit_text(limit, kind)}")))
    return checks


def decimal_checks(f: FieldDecl) -> list[tuple[str, str, str]]:
    value, checks = f"self.{f.name}", []
    digits, places = f.limits.get("max_digits"), f.limits.get("decimal_places")
    if digits is not None:
        message = f"Decimal input should have no more than {digits} digit{plural(digits)} in total"
        checks.append((f"_model_digits({value}) > {digits}", "decimal_max_digits", repr(message)))
    if places is not None:
        message = f"Decimal input should have no more than {places} decimal place{plural(places)}"
        checks.append((f"_model_places({value}) > {places}", "decimal_max_places", repr(message)))
    if places is not None and digits is not None:
        room = max(digits - places, 0)
        message = f"Decimal input should have no more than {room} digit{plural(room)} before the decimal point"
        test = f"_model_digits({value}) - _model_places({value}) > {room}"
        checks.append((test, "decimal_whole_digits", repr(message)))
    return checks


def zone_checks(f: FieldDecl) -> list[tuple[str, str, str]]:
    zoned = f.limits[ZONED]
    kind, words = ("aware", "have") if zoned else ("naive", "not have")
    test = f"self.{f.name}.tzinfo is {'' if zoned else 'not '}None"
    return [(test, f"timezone_{kind}", repr(f"Input should {words} timezone info"))]


def constraint_checks(f: FieldDecl, kind: str) -> list[tuple[str, str, str]]:
    if ZONED in f.limits:
        return zone_checks(f)
    sized = [k for k in f.limits if k in LENGTH_KEYS]
    numeric = [k for k in f.limits if k not in LENGTH_KEYS]
    if sized and kind not in ("str", *COUNTED):
        message = f"`{sized[0]}` applies to `str`, `list`, `set`, `dict`, `tuple` and `SecretStr` fields"
        raise error_at(f.node, Code.INVALID_ARGUMENTS, message, help_only(CHECK_ADVICE))
    if numeric and kind not in ("int", "float", "Decimal"):
        raise error_at(f.node, Code.INVALID_ARGUMENTS, f"`{numeric[0]}` applies to `int`, `float` and `Decimal` fields")
    digits = [k for k in numeric if k in DIGIT_KEYS]
    if digits and kind != "Decimal":
        raise error_at(f.node, Code.INVALID_ARGUMENTS, f"`{digits[0]}` applies to `Decimal` fields")
    if kind == "Decimal":
        return [*decimal_checks(f), *number_checks(f, kind)]
    return [*number_checks(f, kind), *sized_checks(f, kind)] if kind in ("int", "float") else sized_checks(f, kind)


def pattern_checks(f: FieldDecl, core: ast.expr) -> list[tuple[str, str, str]]:
    if f.pattern is None:
        return []
    if type_name(core) != "str":
        message = "`pattern` applies to `str` and `EmailStr` fields"
        raise error_at(f.node, Code.INVALID_ARGUMENTS, message, help_only(CHECK_ADVICE))
    test = f"not ttw__native_model_matches({f.pattern_at}, self.{f.name})"
    return [(test, "string_pattern_mismatch", repr(f"String should match pattern '{f.pattern}'"))]


def number_patterns(decls: Iterable[ModelDecl], errors: Diagnostics) -> list[Regex]:
    found: dict[str, Regex] = {}
    for f in [held for decl in decls for own in decl.fields for held in (own, *later_in(own))]:
        with errors.within():
            if f.pattern is not None:
                found[f.pattern] = found.get(f.pattern) or compile_regex(f.pattern, f.node)
                f.pattern_at = list(found).index(f.pattern)
    return list(found.values())


def effective(f: FieldDecl) -> FieldDecl:
    return replace(f, limits={**f.config_limits, **f.limits}) if f.config_limits else f


def chain_lines(f: FieldDecl, shown: str) -> list[str]:
    core, optional = core_of(f.annotation)
    lines: list[str] = []
    checks = [*constraint_checks(effective(f), kind_of(core)), *pattern_checks(f, core)]
    for i, (condition, kind, message) in enumerate(checks):
        lines += [f"{'if' if i == 0 else 'elif'} {condition}:", f"    {error_call(f, kind, message, shown)}"]
    return [f"if self.{f.name} is not None:", *indented(lines)] if optional and lines else lines


def email_part(value: str, part: int) -> str:
    return f"ttw__native_email_part({value}, {part})"


def email_check(f: FieldDecl, where: str, value: str, failed: list[str], passed: list[str]) -> list[str]:
    why = f"_why_{f.name}"
    message = f"'value is not a valid email address: ' + {why}"
    context = reason_context(f, why)
    error = f"_errors.append(_model_custom({where}, {message}, 'value_error', repr({value}), 'str'{context}))"
    return [
        f"{why} = {email_part(value, 0)}",
        f'if {why} != "":',
        *indented([error, *failed]),
        "else:",
        *indented(passed),
    ]


def email_items(f: FieldDecl) -> list[str]:
    name, index = f.name, f"_i_{f.name}"
    item = f"self.{name}[{index}]"
    where = item_loc(f, where_text(f), index)
    passed = [f"_mail_{name}.append({email_part(item, 1)})"]
    loop = email_check(f, where, item, [f"_good_{name} = False"], passed)
    return [
        f"_mail_{name}: list[str] = []",
        f"_good_{name} = True",
        f"for {index} in range(len(self.{name})):",
        *indented(loop),
        f"if _good_{name}:",
        f"    self.{name} = _mail_{name}",
    ]


def names_email(f: FieldDecl) -> bool:
    return any(isinstance(n, ast.Name) and n.id == "EmailStr" for n in walk(f.annotation))


def email_lines(f: FieldDecl) -> list[str]:
    if not names_email(f):
        return []
    core, optional = core_of(f.annotation)
    value = f"self.{f.name}"
    if isinstance(core, ast.Name):
        lines = email_check(f, where_text(f), value, [], [f"{value} = {email_part(value, 1)}"])
    elif isinstance(core, ast.Subscript) and generic_name(core) == "list" and tree_text(core.slice) == "EmailStr":
        lines = email_items(f)
    else:
        message = "an `EmailStr` is a field alone, optional, or the item of a `list`; write other shapes as `str`"
        raise error_at(f.node, Code.UNSUPPORTED_SYNTAX, message)
    return [f"if {value} is not None:", *indented(lines)] if optional else lines


def strip_lines(f: FieldDecl) -> list[str]:
    core, optional = core_of(f.annotation)
    if kind_of(core) != "str":
        return []
    line = f"self.{f.name} = ttw__native_model_trim(self.{f.name})"
    return [f"if self.{f.name} is not None:", f"    {line}"] if optional else [line]

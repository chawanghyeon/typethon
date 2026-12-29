import ast
import string

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Fix, error_at, help_only, replaced
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.types import (
    INT,
    NONE,
    STR,
    DictT,
    Mode,
    OptT,
    Type,
    class_name,
    members_of,
    present,
    show,
    union_of,
)
from typethon.middle.version import PYTHON
from typethon.syntax.astutil import source_text, stands_for
from typethon.syntax.calls import sole_argument
from typethon.syntax.expressions import is_none, named
from typethon.syntax.new_nodes import called
from typethon.typeck.arguments import rewritten_call, typed_arguments
from typethon.typeck.method_calls import receive
from typethon.typeck.state import FnCtxt
from typethon.typeck.templates import Uses, define

KEYED = string.Template("""def ttw__table(ttw__given) -> dict[int, $value]:
    table: dict[int, $value] = {}
    for key, to in ttw__given.items():
        table[$read] = to
    return table
""")
TABLE = "translatetable" if PYTHON >= 314 else "translate table"
LETTER = f"""def ttw__letter(key: str) -> int:
    if len(key) != 1:
        raise ValueError("string keys in {TABLE} must be of length 1")
    return ord(key)
"""
PAIRED = string.Template("""def ttw__table(ttw__a, ttw__b$dropped) -> dict[int, $value]:
    if len(ttw__a) != len(ttw__b):
        raise ValueError("the first two maketrans arguments must have equal length")
    table: dict[int, $value] = {ord(a): ord(b) for a, b in zip(ttw__a, ttw__b, strict=True)}
$drops    return table
""")
DROPS = "    for c in ttw__z:\n        table[ord(c)] = None\n"
TRANSLATED = string.Template("""def ttw__translated(ttw__text, ttw__table) -> str:
    out: list[str] = []
    for c in ttw__text:
        at = ord(c)
        if at not in ttw__table:
            out.append(c)
            continue
        to = ttw__table[at]
$cases    return "".join(out)
""")
PUT = {
    "int": """            if to < 0 or to > 1114111:
                raise ValueError("character mapping must be in range(0x110000)")
            out.append(chr(to))
""",
    "str": "            out.append(to)\n",
}
TABLE = "a table has the types `str.maketrans` gives: `dict[int, int]`, `dict[int, str]` or either with `None`"


def is_maketrans(e: ast.expr) -> bool:
    return (
        isinstance(e, ast.Call)
        and isinstance(e.func, ast.Attribute)
        and e.func.attr == "maketrans"
        and named(e.func.value, ("str",))
    )


def put_members(t: Type) -> list[Type]:
    held = present(t) or t
    return [m for m in members_of(held) if m != NONE]


def is_table(t: Type) -> bool:
    return isinstance(t, DictT) and t.key in (INT, STR) and all(m in (INT, STR) for m in put_members(t.value))


def written_table(cx: FnCtxt, e: ast.expr) -> Type | None:
    if not isinstance(e, ast.Dict) or None in e.keys or not e.keys or e.keys[0] is None:
        return None
    key = cx.enter.expr(cx, e.keys[0], None, Mode.READ)
    given = [cx.enter.expr(cx, v, None, Mode.READ) for v in e.values if not is_none(v)]
    kinds: list[Type] = [t for t in (INT, STR) if t in given]
    if any(t not in kinds for t in given):
        return None
    held = kinds[0] if len(kinds) == 1 else union_of(kinds, e, {}) if kinds else STR
    return DictT(key, held if len(given) == len(e.values) else OptT(held))


def keyed_table(cx: FnCtxt, e: ast.Call) -> Type:
    [given] = typed_arguments(cx, e, [(written_table(cx, e.args[0]), Mode.READ)], "`str.maketrans`")
    if not isinstance(given, DictT) or not is_table(given):
        message = f"`str.maketrans` of one argument takes a dict from texts of length 1, got {show(given)}"
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, message, help_only(TABLE))
    uses = Uses(cx, e)
    letter = uses.of(define(Uses(cx, e), "$letter", LETTER, [STR])) if given.key == STR else ""
    source = KEYED.substitute(value=show(given.value), read=f"{letter}(key)" if letter else "key")
    name = define(uses, f"$table({show(given)})", source, [given])
    return rewritten_call(cx, e, called(name, e.args, e))


def paired_table(cx: FnCtxt, e: ast.Call) -> Type:
    typed_arguments(cx, e, [(STR, Mode.READ)] * len(e.args), "`str.maketrans`")
    drops = len(e.args) == 3
    value = "int | None" if drops else "int"
    source = PAIRED.substitute(dropped=", ttw__z" if drops else "", value=value, drops=DROPS if drops else "")
    name = define(Uses(cx, e), f"$table{len(e.args)}", source, [STR] * len(e.args))
    return rewritten_call(cx, e, called(name, e.args, e))


def maketrans(cx: FnCtxt, e: ast.Call) -> Type:
    if not 1 <= len(e.args) <= 3 or e.keywords:
        message = "`str.maketrans` takes a dict, or two texts and a third with the characters to delete"
        raise error_at(e, Code.INVALID_ARGUMENTS, message)
    return keyed_table(cx, e) if len(e.args) == 1 else paired_table(cx, e)


def put_cases(t: Type) -> str:
    members = put_members(t)
    if len(members) > 1:
        tests = [f"isinstance(to, {class_name(m)})" for m in members]
    else:
        tests = ["to is not None" if isinstance(t, OptT) else "True"]
    parts = [f"        if {test}:\n{PUT[class_name(m)]}" for test, m in zip(tests, members, strict=True)]
    return "".join(parts)


def str_static(cx: FnCtxt, e: ast.Call, f: ast.Attribute) -> Type:
    if f.attr == "maketrans":
        return maketrans(cx, e)
    if f.attr == "__str__" and len(e.args) == 1 and not e.keywords:
        text = source_text(e.args[0])
        kept = text if isinstance(stands_for(e.args[0]), ast.Name | ast.Attribute | ast.Call) else f"({text})"
        fix = Fix(f"write `{kept}`", Applicability.UNSAFE, (replaced(e, kept),))
        raise error_at(f, Code.UNRESOLVED_ATTRIBUTE, "`str.__str__` gives the `str` it is given", fix)
    raise error_at(
        f,
        Code.UNRESOLVED_ATTRIBUTE,
        f"`str.{f.attr}` is not supported; call the method on a string",
        help_only(f"write `text.{f.attr}(...)`"),
    )


def translated(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: Type) -> Type | None:
    if f.attr != "translate" or recv != STR:
        return None
    receive(cx, f.value, recv, Mode.READ)
    table = sole_argument(e)
    if isinstance(table, ast.Call) and is_maketrans(table) and len(table.args) in (2, 3) and not table.keywords:
        cx.arguments[e] = list(table.args)
        typed_arguments(cx, e, [(STR, Mode.READ)] * len(table.args), "`str.maketrans`")
        cx.calls[e] = Intrinsic.TRANSLATE
        return STR
    written = None if table is None else written_table(cx, table)
    [given] = typed_arguments(cx, e, [(written, Mode.READ)], "`translate`")
    if not isinstance(given, DictT) or given.key != INT or not is_table(given):
        message = f"`translate` takes a table from the numbers of characters, got {show(given)}"
        raise error_at(e, Code.INVALID_ARGUMENTS, message, help_only(TABLE))
    assert isinstance(e.func, ast.Attribute)
    source = TRANSLATED.substitute(cases=put_cases(given.value))
    name = define(Uses(cx, e), f"$translated({show(given)})", source, [STR, given])
    return rewritten_call(cx, e, called(name, [e.func.value, *e.args], e))

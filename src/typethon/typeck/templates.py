import ast
import string
from collections.abc import Callable
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Fix, error_at, help_only, replaced
from typethon.lowering.builtin_lowering import FORMATTED
from typethon.lowering.templates import UNREAD_VALUES, reads_values
from typethon.middle.natives import built
from typethon.middle.special import FORMAT
from typethon.middle.types import (
    BOOL,
    BYTES,
    EXCEPTION,
    FLOAT,
    INT,
    JSONV,
    NONE,
    SCALARS,
    STR,
    ClassT,
    DictT,
    DynT,
    EnumT,
    IterT,
    ListT,
    Mode,
    OpaqueT,
    OptT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    class_name,
    member_help,
    plain,
    printable,
    show,
)
from typethon.syntax.astutil import LOCATED, source_text
from typethon.syntax.calls import sole_argument
from typethon.syntax.expressions import is_none, string_literal
from typethon.syntax.made_names import MADE, made_name
from typethon.syntax.new_nodes import called, constants_at, joined_text
from typethon.syntax.walk import walk
from typethon.typeck.arguments import rewritten_call
from typethon.typeck.collect import signature
from typethon.typeck.distinct import distinct_of
from typethon.typeck.instances import settle_names
from typethon.typeck.lineage import class_type, generic_in, method_named
from typethon.typeck.shown import plain_class, require_shown
from typethon.typeck.state import FnCtxt

TEMPLATE_METHODS = ("format", "format_map")
READS_AS_NUMBER = ("__float__", "__int__", "__index__", "__getitem__")
NOT_A_MAPPING = "format requires a mapping"
Held = tuple[str, Type]

SHOWN = string.Template("""def ttw__shown(ttw__v, ttw__how, ttw__spec) -> str:
    if ttw__how == 0:
$direct
    text = f"{ttw__v!s}" if ttw__how == 115 else repr(ttw__v)
    if ttw__how == 97:
        text = ttw__native_ascii(text)
    return ttw__native_format(text, ttw__spec)
""")
SHOWN_OPTIONAL = string.Template("""def ttw__shown(ttw__v, ttw__how, ttw__spec) -> str:
    if ttw__v is None:
        if ttw__how == 0 and ttw__spec != "":
            raise TypeError("unsupported format string passed to NoneType.__format__")
        return ttw__native_format("None", ttw__spec)
    return $inner(ttw__v, ttw__how, ttw__spec)
""")
BY_SPEC = '        return f"{ttw__v:{ttw__spec}}"'
WITHOUT_SPEC = string.Template("""        if ttw__spec != "":
            raise TypeError("unsupported format string passed to " + $name + ".__format__")
        return f"{ttw__v}\"""")
PRINTED = string.Template("""def ttw__printed(ttw__v, ttw__kind, ttw__prec, ttw__alt) -> str:
    if ttw__kind == 115:
        return f"{ttw__v!s}"
    if ttw__kind == 114:
        return repr(ttw__v)
    if ttw__kind == 97:
        return ttw__native_ascii(repr(ttw__v))
$number
""")
PRINTED_OPTIONAL = string.Template("""def ttw__printed(ttw__v, ttw__kind, ttw__prec, ttw__alt) -> str:
    if ttw__v is None:
        if ttw__kind == 115 or ttw__kind == 114 or ttw__kind == 97:
            return "None"
        return ttw__native_percent_other("NoneType", ttw__kind)
    return $inner(ttw__v, ttw__kind, ttw__prec, ttw__alt)
""")
SHOWN_BY_KIND = string.Template("""def ttw__shown(ttw__v, ttw__how, ttw__spec) -> str:
$tests
""")
PRINTED_BY_KIND = string.Template("""def ttw__printed(ttw__v, ttw__kind, ttw__prec, ttw__alt) -> str:
$tests
""")
SHOWN_JSON = """    kind = "dict" if isinstance(ttw__v, dict) else "NoneType" if ttw__v is None else "list"
    if ttw__how == 0 and ttw__spec != "":
        raise TypeError("unsupported format string passed to " + kind + ".__format__")
    text = str(ttw__v)
    return ttw__native_format(ttw__native_ascii(text) if ttw__how == 97 else text, ttw__spec)"""
PRINTED_JSON = """    text = str(ttw__v)
    if ttw__kind == 115 or ttw__kind == 114:
        return text
    if ttw__kind == 97:
        return ttw__native_ascii(text)
    kind = "dict" if isinstance(ttw__v, dict) else "NoneType" if ttw__v is None else "list"
    return ttw__native_percent_other(kind, ttw__kind)"""
SHOWN_ARGUMENTS = "ttw__how, ttw__spec"
PRINTED_ARGUMENTS = "ttw__kind, ttw__prec, ttw__alt"
TOLD_APART = (BOOL, INT, FLOAT, STR)
WHOLE_NUMBER = string.Template("    return ttw__native_percent_int(int($read), ttw__kind, ttw__prec, ttw__alt)")
REAL_NUMBER = """    if ttw__kind == 100 or ttw__kind == 105 or ttw__kind == 117:
        return ttw__native_percent_int(int(ttw__v), ttw__kind, ttw__prec, ttw__alt)
    return ttw__native_percent_real(ttw__v, ttw__kind, ttw__prec, ttw__alt)"""
FORMAT_DRIVER = string.Template("""def ttw__format(ttw__t, ttw__state, ttw__depth$params) -> str:
    out = ""
    at = 0
    used = ttw__state
    while True:
        field = ttw__native_field_next(ttw__t, at)
        out += ttw__native_field_text(ttw__t, at)
        if field < 0:
            return out
        slot = ttw__native_field_slot(ttw__t, field, used, $count)
        used = ttw__native_field_state(ttw__t, field, used)
        name = ttw__native_field_name(ttw__t, field)
        if slot < 0$missing:
            raise KeyError(name)
        how = ttw__native_field_how(ttw__t, field)
        spec = ttw__native_field_spec(ttw__t, field)
        if ttw__native_field_nested(ttw__t, field, ttw__depth):
            inner = spec
            spec = ttw__format(inner, used, ttw__depth + 1$params)
            used = ttw__native_fields_counted(inner, used)
$cases
        at = ttw__native_field_end(ttw__t, field)
""")
PERCENT_DRIVER = string.Template("""def ttw__percent(ttw__t$params) -> str:
    out = ""
    at = 0
    used = 0
    key = ""
    while True:
        here = ttw__native_percent_next(ttw__t, at)
        out += ttw__native_percent_text(ttw__t, at)
        if here < 0:
            break
        keyed = ttw__native_percent_keyed(ttw__t, here, $refusal)
        if keyed:
            key = ttw__native_percent_key(ttw__t, here)
            used = 0
            if $missing:
                raise KeyError(key)
        width = ttw__native_percent_width(ttw__t, here)
        if ttw__native_percent_starred(ttw__t, here, False):
            if used >= $count:
                raise TypeError("not enough arguments for format string")
            width = int($item(used, keyed, key, 42, -1, False$params))
            used += 1
        prec = ttw__native_percent_prec(ttw__t, here)
        if ttw__native_percent_starred(ttw__t, here, True):
            if used >= $count:
                raise TypeError("not enough arguments for format string")
            prec = ttw__native_percent_star(int($item(used, keyed, key, 42, -1, False$params)))
            used += 1
        if ttw__native_percent_kind(ttw__t, here) == 37 and ttw__native_percent_end(ttw__t, here) == here + 1:
            out += "%"
        else:
            if used >= $count:
                raise TypeError("not enough arguments for format string")
            kind = ttw__native_percent_known(ttw__t, here)
            text = $item(used, keyed, key, kind, prec, ttw__native_percent_alt(ttw__t, here)$params)
            used += 1
            out += ttw__native_percent_laid(text, ttw__t, here, width, prec)
        at = ttw__native_percent_end(ttw__t, here)
$ending
    return out
""")
ALL_USED = string.Template("""    if used < $count:
        raise TypeError("not all arguments converted during string formatting")""")
ITEM_HEAD = "def ttw__item(ttw__at, ttw__keyed, ttw__key, ttw__kind, ttw__prec, ttw__alt"
ITEM_END = '    raise TypeError("not enough arguments for format string")'
WHOLE_DISPLAY = string.Template("""    text = $text
    if ttw__kind == 115 or ttw__kind == 114:
        return text
    if ttw__kind == 97:
        return ttw__native_ascii(text)
    return ttw__native_percent_other("dict", ttw__kind)""")


@dataclass(frozen=True)
class Given:
    node: ast.expr
    percent: bool
    alone: bool = True


@dataclass
class Uses:
    cx: FnCtxt
    at: ast.AST
    names: dict[str, str] = field(default_factory=dict)

    def of(self, name: str) -> str:
        alias = next((a for a, held in self.names.items() if held == name), f"{MADE}use{len(self.names)}")
        self.names[alias] = name
        return alias


@dataclass
class Values:
    given: list[ast.expr] = field(default_factory=list)
    types: list[Type] = field(default_factory=list)
    labels: list[str] = field(default_factory=list)
    fixed: list[Held] = field(default_factory=list)
    named: dict[str, Held] = field(default_factory=dict)
    items: Held | None = None
    table: Held | None = None
    counted: str = ""
    refusal: str = NOT_A_MAPPING
    mapping: bool = False
    display: str = ""

    def add(self, e: ast.expr, t: Type, label: str = "") -> str:
        self.given.append(e)
        self.types.append(t)
        self.labels.append(f"{label}{show(t)}")
        return f"{MADE}a{len(self.given) - 1}"

    def count(self) -> str:
        written = str(len(self.fixed)) if self.items is None else f"len({self.items[0]})"
        return self.counted or written

    def params(self) -> str:
        return "".join(f", {MADE}a{i}" for i in range(len(self.given)))

    def named_here(self, head: str) -> str:
        kind = "dict " if self.display else "map " if self.counted == "-1" else ""
        return f"${head}({kind}{', '.join(self.labels)})"


def text_fix(given: Given) -> Fix:
    if not given.alone:
        return help_only("give a list or a tuple of texts, made with `str(...)` of each value")
    text = source_text(given.node)
    return Fix(f"give its text, `str({text})`", Applicability.UNSAFE, (replaced(given.node, f"str({text})"),))


def reads_written_spec(cx: FnCtxt, t: Type, percent: bool) -> bool:
    if distinct_of(cx, t) is not None:
        return True
    return isinstance(t, OpaqueT) and (t.rules.number or (bool(t.rules.formatter) and not percent))


def cannot_show(t: Type) -> bool:
    return t == NONE or (t not in (*SCALARS, EXCEPTION) and not isinstance(t, OpaqueT) and not printable(t))


def told_apart(t: Type) -> bool:
    return t in TOLD_APART or isinstance(t, ClassT | DynT | EnumT)


def refused_kind(cx: FnCtxt, t: Type, given: Given) -> tuple[str, Fix | None] | None:
    running = "a template read while the program runs"
    if t == JSONV:
        return None
    if isinstance(t, UnionT) and all(told_apart(m) for m in t.members):
        return next((found for m in t.members if (found := refused_kind(cx, m, given)) is not None), None)
    if isinstance(t, UnionT):
        return f"{running} takes no {show(t)}, as each of its types is formatted its own way", member_help(t)
    if reads_written_spec(cx, t, given.percent):
        return f"{running} does not format a {show(t)}", text_fix(given)
    found = next((name for name in READS_AS_NUMBER if given.percent and method_named(cx, t, name) is not None), None)
    if found is not None:
        return f"`%` with {running} does not call `{found}` of `{show(t)}`", text_fix(given)
    return (f"a template cannot show {show(t)}", None) if cannot_show(t) else None


def require_template_value(cx: FnCtxt, t: Type, given: Given) -> None:
    held = t.inner if isinstance(t, OptT) else t
    refused = refused_kind(cx, held, given)
    if refused is not None:
        raise error_at(given.node, Code.INVALID_FORMAT, *refused)
    formatted = not given.percent and method_named(cx, held, FORMAT) is not None
    if not formatted:
        require_shown(cx, t, given.node, Code.INVALID_FORMAT)
    hidden = plain_class(cx, t, given.node, "repr")
    if hidden is not None:
        message = f"a template may ask for the `repr` of `{hidden}`, where CPython prints its address"
        fix = help_only("add `@dataclass`, or define `__repr__`") if formatted else text_fix(given)
        raise error_at(given.node, Code.INVALID_FORMAT, message, fix)


def raw_type(cx: FnCtxt, e: ast.expr) -> Type:
    return OptT(STR) if is_none(e) else cx.enter.expr(cx, e, None, Mode.READ)


def held_type(cx: FnCtxt, t: Type, given: Given) -> Type:
    require_template_value(cx, t, given)
    if isinstance(t, ClassT | DynT) and t.name in cx.classes:
        return class_type(cx, t.name)
    return plain(t)


def typed_value(cx: FnCtxt, e: ast.expr, percent: bool) -> Type:
    return held_type(cx, raw_type(cx, e), Given(e, percent))


def spread_items(cx: FnCtxt, v: Values, e: ast.expr, percent: bool) -> None:
    t, part = raw_type(cx, e), Given(e, percent, alone=False)
    if isinstance(t, TupleT):
        read = v.add(e, t, "*")
        v.fixed += [(f"{read}[{i}]", held_type(cx, item, part)) for i, item in enumerate(t.elems)]
    elif isinstance(t, ListT):
        v.items = (v.add(e, t, "*"), held_type(cx, t.elem, part))
    else:
        text = f"list({source_text(e)})"
        fix = Fix(f"write `{text}`", Applicability.UNSAFE, (replaced(e, text),))
        message = f"`*` before a value of a template takes a list or a tuple, got {show(t)}"
        raise error_at(e, Code.INVALID_ARGUMENTS, message, fix if isinstance(t, SetT | DictT | IterT) else None)


def spread_table(cx: FnCtxt, v: Values, e: ast.expr, what: str) -> None:
    t = raw_type(cx, e)
    if not isinstance(t, DictT) or t.key != STR:
        advice = help_only("pass each value by its name, as `name=value`")
        raise error_at(e, Code.INVALID_ARGUMENTS, f"{what} takes a dict with `str` keys, got {show(t)}", advice)
    v.table = (v.add(e, t, "**"), held_type(cx, t.value, Given(e, False, alone=False)))


def format_values(cx: FnCtxt, e: ast.Call) -> Values:
    packed = [a for a in e.args if isinstance(a, ast.Starred)]
    tables = [kw for kw in e.keywords if kw.arg is None]
    if (packed and len(e.args) > 1) or (tables and len(e.keywords) > 1):
        message = "a template read while the program runs takes one `*` or the values, and one `**` or the names"
        raise error_at(e, Code.INVALID_ARGUMENTS, message, help_only("put every value in one list, or in one dict"))
    v = Values()
    for a in e.args:
        if isinstance(a, ast.Starred):
            spread_items(cx, v, a.value, False)
        else:
            t = typed_value(cx, a, False)
            v.fixed.append((v.add(a, t), t))
    for kw in e.keywords:
        if kw.arg is None:
            spread_table(cx, v, kw.value, "`**` before a value of a template")
        else:
            t = typed_value(cx, kw.value, False)
            v.named[kw.arg] = (v.add(kw.value, t, f"{kw.arg}="), t)
    return v


def map_values(cx: FnCtxt, e: ast.Call) -> Values:
    given = sole_argument(e)
    if given is None:
        raise error_at(e, Code.INVALID_ARGUMENTS, "`format_map` takes one dict")
    v = Values(counted="-1")
    spread_table(cx, v, given, "`format_map`")
    return v


def literal_keys(e: ast.expr) -> list[str] | None:
    if not isinstance(e, ast.Dict):
        return None
    keys = [None if key is None else string_literal(key) for key in e.keys]
    names = [key for key in keys if key is not None]
    return names if len(names) == len(keys) == len(set(names)) else None


def display_values(cx: FnCtxt, e: ast.Dict, names: list[str]) -> Values:
    v = Values(counted="1", refusal="", mapping=True)
    parts = []
    for name, value in zip(names, e.values, strict=True):
        t = typed_value(cx, value, True)
        read = v.add(value, t, f"{name!r}: ")
        v.named[name] = (read, t)
        parts.append(f"{f'{name!r}: '!r} + repr({read})")
    v.display = " + ".join([repr("{"), " + ', ' + ".join(parts), repr("}")]) if parts else repr("{}")
    return v


def tuple_values(cx: FnCtxt, e: ast.Tuple) -> Values:
    v = Values()
    for item in e.elts:
        t = typed_value(cx, item, True)
        v.fixed.append((v.add(item, t, "item "), t))
    return v


def percent_values(cx: FnCtxt, e: ast.expr) -> Values:
    names = literal_keys(e)
    if isinstance(e, ast.Dict) and names is not None:
        return display_values(cx, e, names)
    if isinstance(e, ast.Tuple):
        return tuple_values(cx, e)
    v, given = Values(), raw_type(cx, e)
    if isinstance(given, TupleT | VarTupleT):
        spread_items(cx, v, e, True)
        return v
    t = held_type(cx, given, Given(e, True))
    read = v.add(e, t)
    v.fixed.append((read, t))
    if isinstance(t, DictT) and t.key == STR:
        v.refusal, v.mapping = "", True
        v.table = (read, held_type(cx, t.value, Given(e, True, alone=False)))
    elif isinstance(t, ListT | DictT) or t == BYTES:
        kind = "byte" if t == BYTES else "list"
        v.mapping = True
        v.refusal = f"{kind} indices must be integers or slices, not str"
    return v


def define(uses: Uses, name: str, source: str, types: list[Type]) -> str:
    cx = uses.cx
    if name in cx.funcs:
        return name
    node = built(source, uses.at)[0]
    assert isinstance(node, ast.FunctionDef)
    names = {made_name(alias): real for alias, real in uses.names.items()} | {node.name: name}
    node.name = name
    for n in walk(node):
        if isinstance(n, LOCATED):
            n.lineno = n.end_lineno = 0
        if isinstance(n, ast.Name):
            n.id = names.get(n.id, n.id)
    settle_names(cx, node)
    signature(cx, node, None, tuple(types))
    return name


def type_text(t: Type) -> str:
    if isinstance(t, ClassT | DynT) or t == EXCEPTION:
        return f"type({MADE}v).__name__"
    return repr(t.name if isinstance(t, OpaqueT) else class_name(t))


def by_kind(uses: Uses, t: Type, made: Callable[[FnCtxt, Type, ast.AST], str], arguments: str) -> list[str]:
    kinds = sorted(t.members, key=lambda m: m != BOOL) if isinstance(t, UnionT) else TOLD_APART
    lines = []
    for m in kinds:
        call = f"{uses.of(made(uses.cx, plain(m), uses.at))}({MADE}v, {arguments})"
        name = uses.of(m.name) if isinstance(m, ClassT | DynT | EnumT) else show(m)
        last = isinstance(t, UnionT) and m == kinds[-1]
        lines.append(f"    return {call}" if last else f"    if isinstance({MADE}v, {name}):\n        return {call}")
    return lines


def shown_function(cx: FnCtxt, t: Type, at: ast.AST) -> str:
    uses = Uses(cx, at)
    if t == JSONV or isinstance(t, UnionT):
        tests = [*by_kind(uses, t, shown_function, SHOWN_ARGUMENTS), *([SHOWN_JSON] if t == JSONV else [])]
        source = SHOWN_BY_KIND.substitute(tests="\n".join(tests))
    elif isinstance(t, OptT):
        source = SHOWN_OPTIONAL.substitute(inner=uses.of(shown_function(cx, plain(t.inner), at)))
    else:
        by_spec = t in FORMATTED or isinstance(t, EnumT) or method_named(cx, t, FORMAT) is not None
        source = SHOWN.substitute(direct=BY_SPEC if by_spec else WITHOUT_SPEC.substitute(name=type_text(t)))
    return define(uses, f"$shown({show(t)})", source, [t, INT, STR])


def number_text(cx: FnCtxt, t: Type) -> str:
    held = cx.enums[t.name].value_type() if isinstance(t, EnumT) and cx.enums[t.name].mixin else t
    read = f"{MADE}v.value" if isinstance(t, EnumT) else f"{MADE}v"
    if held in (INT, BOOL):
        return WHOLE_NUMBER.substitute(read=read)
    if held == FLOAT:
        return REAL_NUMBER
    if held == STR:
        return f"    return ttw__native_percent_char({read}, ttw__kind)"
    return f"    return ttw__native_percent_other({type_text(t)}, ttw__kind)"


def printed_function(cx: FnCtxt, t: Type, at: ast.AST) -> str:
    uses = Uses(cx, at)
    if t == JSONV or isinstance(t, UnionT):
        tests = [*by_kind(uses, t, printed_function, PRINTED_ARGUMENTS), *([PRINTED_JSON] if t == JSONV else [])]
        source = PRINTED_BY_KIND.substitute(tests="\n".join(tests))
    elif isinstance(t, OptT):
        source = PRINTED_OPTIONAL.substitute(inner=uses.of(printed_function(cx, plain(t.inner), at)))
    else:
        source = PRINTED.substitute(number=number_text(cx, t))
    return define(uses, f"$printed({show(t)})", source, [t, INT, INT, BOOL])


def missing(v: Values, key: str) -> str:
    if v.table is not None:
        return f"{key} not in {v.table[0]}"
    return " and ".join(f"{key} != {name!r}" for name in v.named)


def cases(v: Values, keyed: str, slot: str, key: str) -> list[tuple[str, Held]]:
    found: list[tuple[str, Held]] = []
    if v.table is not None:
        found.append((keyed, (f"{v.table[0]}[{key}]", v.table[1])))
    found += [(f"{keyed} and {key} == {name!r}", held) for name, held in v.named.items()]
    found += [(f"{slot} == {i}", held) for i, held in enumerate(v.fixed)]
    if v.items is not None:
        found.append((f"{slot} >= 0", (f"{v.items[0]}[{slot}]", v.items[1])))
    return found


def format_function(cx: FnCtxt, v: Values, at: ast.AST) -> str:
    uses, lines = Uses(cx, at), []
    for test, (read, t) in cases(v, "slot < 0", "slot", "name"):
        use = uses.of(shown_function(cx, t, at))
        lines += [f"        if {test}:", f"            out += {use}({read}, how, spec)"]
    lacking = missing(v, "name")
    source = FORMAT_DRIVER.substitute(
        params=v.params(),
        count=v.count(),
        missing=f" and {lacking}" if lacking else "",
        cases="\n".join(lines),
    )
    return define(uses, v.named_here("format"), source, [STR, INT, INT, *v.types])


def item_function(cx: FnCtxt, v: Values, at: ast.AST) -> str:
    uses, lines = Uses(cx, at), [f"{ITEM_HEAD}{v.params()}) -> str:"]
    for test, (read, t) in cases(v, f"{MADE}keyed", f"{MADE}at", f"{MADE}key"):
        use = uses.of(printed_function(cx, t, at))
        lines += [f"    if {test}:", f"        return {use}({read}, ttw__kind, ttw__prec, ttw__alt)"]
    lines.append(WHOLE_DISPLAY.substitute(text=v.display) if v.display else ITEM_END)
    return define(uses, v.named_here("item"), "\n".join(lines), [INT, BOOL, STR, INT, INT, BOOL, *v.types])


def percent_function(cx: FnCtxt, v: Values, at: ast.AST) -> str:
    uses = Uses(cx, at)
    source = PERCENT_DRIVER.substitute(
        params=v.params(),
        count=v.count(),
        refusal=repr(v.refusal),
        missing=missing(v, "key") or "len(key) >= 0",
        item=uses.of(item_function(cx, v, at)),
        ending="" if v.mapping else ALL_USED.substitute(count=v.count()),
    )
    return define(uses, v.named_here("percent"), source, [STR, *v.types])


def reject_constant_path(template: ast.expr, method: str) -> None:
    text = string_literal(template)
    try:
        names = [name for _, name, _, _ in string.Formatter().parse(text or "") if name]
    except ValueError:
        return
    path = next((name for name in names if "." in name or "[" in name), None)
    if path is not None:
        raise error_at(
            template,
            Code.INVALID_FORMAT,
            f"the field `{path}` reads a part of a value, which only a template written at the call may do",
            help_only(f"write the template where `{method}` is called, or pass the part as a value of its own"),
        )


def read_by_text(cx: FnCtxt, e: ast.expr, template: ast.expr, v: Values) -> Type:
    return rewritten_call(cx, e, joined_text([template, *v.given], e))


def template_call(cx: FnCtxt, e: ast.Call, f: ast.Attribute, recv: Type) -> Type | None:
    if f.attr not in TEMPLATE_METHODS or recv != STR or distinct_of(cx, recv) is not None:
        return None
    reject_constant_path(f.value, f.attr)
    v = format_values(cx, e) if f.attr == "format" else map_values(cx, e)
    if any(generic_in(cx, t) for t in v.types):
        return read_by_text(cx, e, f.value, v)
    name = format_function(cx, v, e)
    return rewritten_call(cx, e, called(name, [f.value, *constants_at([0, 0], e), *v.given], e))


def percent_call(cx: FnCtxt, e: ast.BinOp, left: Type) -> Type | None:
    if left == BYTES:
        advice = help_only("format a `str` with the same template, and write `.encode()` after it")
        raise error_at(e, Code.UNSUPPORTED_OPERATOR, "`%` does not format a `bytes` template", advice)
    if left != STR or distinct_of(cx, left) is not None:
        return None
    v = percent_values(cx, e.right)
    template = string_literal(e.left)
    if template is not None and v.fixed and not v.mapping and not reads_values(template):
        raise error_at(e, Code.INVALID_FORMAT, UNREAD_VALUES)
    if any(generic_in(cx, t) for t in v.types):
        return read_by_text(cx, e, e.left, v)
    return rewritten_call(cx, e, called(percent_function(cx, v, e), [e.left, *v.given], e))

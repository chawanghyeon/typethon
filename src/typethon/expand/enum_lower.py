import ast
import math
from collections.abc import Sequence
from dataclasses import dataclass, replace

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only
from typethon.middle.program import ClassTools
from typethon.syntax.astutil import placed, source_at
from typethon.syntax.calls import called_name
from typethon.syntax.declarations import is_class_in
from typethon.syntax.expressions import named, signed_literal
from typethon.syntax.names import plain_names
from typethon.syntax.new_nodes import called, loaded, membership, written_call
from typethon.syntax.scopes import NameMap, Shadowing
from typethon.syntax.statements import assigned_target, assigned_value, is_docstring, only_name
from typethon.validate.class_shape import class_parts, distinct_members, plain_enum_kind

KEPT_DUNDERS = ("__str__", "__init__")
DECORATORS = ("property", "staticmethod", "classmethod")
SUNDERS = {"_value_": "value", "_name_": "name"}
REASONS = {
    "__new__": "`__new__` would build the members by hand",
    "_missing_": "`_missing_` would change what a lookup of an unknown value gives",
    "_generate_next_value_": "`_generate_next_value_` would change the numbers `auto()` gives",
    "_ignore_": "`_ignore_` would take names out of the members",
    "__repr__": "`__repr__` would change how a member is shown in a list",
    "__eq__": "`__eq__` would change how members compare",
    "__hash__": "`__hash__` would change how members are keys",
    "__bool__": "`__bool__` would change the truth of a member",
    "__format__": "`__format__` would change how an f-string shows a member",
}
READERS = {"enumerate", "frozenset", "iter", "max", "min", "reversed", "set", "sorted", "sum", "zip"}
READERS |= {"chain", "combinations", "cycle", "extend", "fromkeys", "join", "permutations", "product", "update"}
BEYOND = "an int or float that fits 64 bits, a str or a bool, or a tuple of them"


@dataclass
class Info:
    name: str
    size: int
    aliases: dict[str, str]
    statics: dict[str, str]


@dataclass
class Lowered:
    info: Info
    functions: list[ast.stmt]


def candidate(node: ast.stmt) -> bool:
    return isinstance(node, ast.ClassDef) and plain_enum_kind(node) is not None


def refusal(item: ast.FunctionDef, owner: str) -> CompileError:
    why = REASONS.get(item.name, f"`{item.name}` is not supported in an enum")
    return error_at(
        item,
        Code.INVALID_CLASS_DEFINITION,
        f"{why}, so an enum does not take it",
        help_only(f"remove it from `{owner}`"),
    )


def method_kind(item: ast.FunctionDef, what: str) -> str:
    kinds = [name for name in plain_names(item.decorator_list) if name in DECORATORS]
    if len(kinds) != len(item.decorator_list) or len(kinds) > 1:
        raise error_at(
            item.decorator_list[0],
            Code.INVALID_CLASS_DEFINITION,
            f"a method of {what} takes no decorator but `@property`, `@staticmethod` or `@classmethod`",
        )
    return kinds[0] if kinds else "method"


class Sunders(NameMap):
    def __init__(self, receiver: str) -> None:
        super().__init__({})
        self.receiver = receiver

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if isinstance(node.value, ast.Name) and node.value.id == self.receiver:
            node.attr = SUNDERS.get(node.attr, node.attr)
        return node


def lifted(owner: ast.ClassDef, item: ast.FunctionDef, kind: str) -> ast.FunctionDef:
    args = item.args
    if not args.args and kind != "staticmethod":
        raise error_at(item, Code.INVALID_CLASS_DEFINITION, f"`{item.name}` takes `self` or `cls` first")
    if kind == "classmethod":
        first = args.args.pop(0).arg
        NameMap({first: owner.name}).visit(item)
    elif kind != "staticmethod":
        receiver = args.args[0]
        receiver.annotation = receiver.annotation or loaded(owner.name, receiver)
        Sunders(receiver.arg).visit(item)
    item.decorator_list = []
    NameMap({"Self": owner.name}).visit(item)
    item.name = f"${owner.name}__{item.name}"
    return item


def plain_value(e: ast.expr) -> bool:
    if isinstance(e, ast.Constant):
        return isinstance(e.value, str) or (isinstance(e.value, int) and not isinstance(e.value, bool))
    return called_name(e) == "auto"


def datum(v: object) -> bool:
    if isinstance(v, tuple):
        return bool(v) and all(datum(x) for x in v)
    if isinstance(v, float):
        return math.isfinite(v)
    if isinstance(v, int):
        return abs(v) < 2**63
    return isinstance(v, str)


def literal(e: ast.expr) -> object:
    try:
        found = ast.literal_eval(e)
    except (ValueError, TypeError, SyntaxError, MemoryError, RecursionError):
        found = None
    if not datum(found):
        raise error_at(e, Code.INVALID_CLASS_DEFINITION, f"the value of a member is {BEYOND}")
    return found


def shape(v: object) -> str:
    if isinstance(v, tuple):
        return f"tuple[{', '.join(shape(x) for x in v)}]"
    return type(v).__name__


def chooser(owner: str, name: str, returns: str, members: list[str], values: list[object]) -> str:
    lines = [f"def ${owner}__{name}(self: {owner}) -> {returns}:"]
    for member, value in list(zip(members, values, strict=True))[:-1]:
        lines += [f"    if self == {owner}.{member}:", f"        return {value!r}"]
    return "\n".join([*lines, f"    return {values[-1]!r}"])


def uniform(column: Sequence[object], nodes: Sequence[ast.AST], what: str) -> str:
    first = shape(column[0])
    for value, at in zip(column, nodes, strict=True):
        if shape(value) != first:
            raise error_at(
                at,
                Code.INVALID_CLASS_DEFINITION,
                f"{what} is `{shape(value)}` here and `{first}` in the first member",
                help_only("give every member the same types, such as `1.0` for a float"),
            )
    return first


@dataclass
class Init:
    params: list[str]
    defaults: dict[str, object]
    fields: dict[str, str]
    value: str | None


def field_assign(s: ast.stmt, receiver: str, params: list[str]) -> tuple[str, str] | None:
    if not isinstance(s, ast.Assign | ast.AnnAssign):
        return None
    target, value = assigned_target(s), assigned_value(s)
    kept = isinstance(target, ast.Attribute) and named(target.value, (receiver,))
    return (target.attr, value.id) if kept and isinstance(value, ast.Name) and value.id in params else None


def init_of(item: ast.FunctionDef) -> Init:
    args = item.args
    if args.vararg or args.kwarg or args.kwonlyargs or args.posonlyargs or not args.args:
        raise error_at(
            item, Code.INVALID_CLASS_DEFINITION, "the `__init__` of an enum takes `self` and plain parameters"
        )
    params = [a.arg for a in args.args[1:]]
    given = dict(zip(params[len(params) - len(args.defaults) :], map(literal, args.defaults), strict=True))
    fields: dict[str, str] = {}
    value = None
    for s in item.body:
        found = field_assign(s, args.args[0].arg, params)
        if found is None:
            raise error_at(s, Code.INVALID_CLASS_DEFINITION, "the `__init__` of an enum holds `self.field = parameter`")
        if found[0] == "_value_":
            value = found[1]
        elif found[0].startswith("_") or found[0] in ("name", "value"):
            raise error_at(s, Code.INVALID_CLASS_DEFINITION, f"`{found[0]}` is not a field name an enum can use")
        else:
            fields[found[0]] = found[1]
    return Init(params, given, fields, value)


def bound_args(member: ast.expr, value: object, init: Init) -> list[object]:
    given = list(value) if isinstance(member, ast.Tuple) and isinstance(value, tuple) else [value]
    if len(given) > len(init.params):
        raise error_at(member, Code.INVALID_CLASS_DEFINITION, "the member has more values than `__init__` takes")
    rest = init.params[len(given) :]
    if any(p not in init.defaults for p in rest):
        raise error_at(member, Code.INVALID_CLASS_DEFINITION, "the member has fewer values than `__init__` takes")
    return [*given, *(init.defaults[p] for p in rest)]


@dataclass
class Data:
    sources: list[str]
    fields: dict[str, str]
    shown: tuple[str, ...]


def field_sources(owner: str, members: list[str], values: list[ast.expr], objects: list[object], init: Init) -> Data:
    rows = [bound_args(v, o, init) for v, o in zip(values, objects, strict=True)]
    columns = {p: [row[k] for row in rows] for k, p in enumerate(init.params)}
    data = Data([], {}, ())
    for field, p in init.fields.items():
        returns = uniform(columns[p], values, f"`{field}`")
        data.sources.append(chooser(owner, field, returns, members, columns[p]))
        data.fields[field] = f"${owner}__{field}"
    if init.value is not None:
        uniform(columns[init.value], values, "`_value_`")
        data.shown = tuple(repr(v) for v in columns[init.value])
        data.sources.append(chooser(owner, "value", shape(columns[init.value][0]), members, columns[init.value]))
    return data


def data_functions(owner: str, members: list[str], values: list[ast.expr], init: Init | None) -> Data:
    objects = [literal(v) for v in values]
    returns = uniform(objects, values, "the value of a member")
    data = Data([], {}, ())
    if init is not None:
        data = field_sources(owner, members, values, objects, init)
    if init is None or init.value is None:
        data.shown = tuple(repr(v) for v in objects)
        data.sources.append(chooser(owner, "value", returns, members, objects))
    data.fields["value"] = f"${owner}__value"
    return data


def class_members(node: ast.ClassDef) -> tuple[list[ast.Assign], list[ast.FunctionDef]] | None:
    members, methods, others = class_parts(node)
    others = [item for item in others if not is_docstring(item)]
    waiting = next((item for item in others if isinstance(item, ast.AsyncFunctionDef)), None)
    if waiting is not None:
        raise error_at(waiting, Code.INVALID_CLASS_DEFINITION, "a method of an enum cannot be `async`")
    return None if others else (members, methods)


def only_enum(node: ast.ClassDef) -> bool:
    return [b.id for b in node.bases if isinstance(b, ast.Name)] == ["Enum"]


def refuse_markers(members: list[ast.Assign]) -> None:
    for m in members:
        value = m.value
        marker = value.func if isinstance(value, ast.Call) else None
        name = marker.attr if isinstance(marker, ast.Attribute) else marker.id if isinstance(marker, ast.Name) else ""
        if name in ("member", "nonmember"):
            raise error_at(
                value,
                Code.INVALID_CLASS_DEFINITION,
                f"`{name}` would change which names of the enum are members",
                help_only(
                    "a name assigned a value in an enum body is a member; put other values in a top-level constant"
                ),
            )


def target_name(m: ast.Assign) -> str:
    return only_name(m).id


def set_aside(members: list[ast.Assign]) -> tuple[list[ast.Assign], dict[str, str]]:
    seen: list[str] = []
    aliases: dict[str, str] = {}
    kept: list[ast.Assign] = []
    for m in members:
        if isinstance(m.value, ast.Name) and m.value.id in seen:
            aliases[target_name(m)] = m.value.id
            continue
        seen.append(target_name(m))
        whole = signed_literal(m.value)
        m.value = m.value if whole is None else placed(ast.Constant(whole), m.value)
        kept.append(m)
    return kept, aliases


def names_taken(node: ast.ClassDef, taken: list[str], item: ast.FunctionDef) -> None:
    if item.name in (*taken, "name", "value"):
        raise error_at(item, Code.NAME_CONFLICT, f"`{node.name}` already has a member or method `{item.name}`")


@dataclass
class Lifts:
    functions: list[ast.stmt]
    methods: dict[str, str]
    statics: dict[str, str]
    properties: dict[str, str]
    text: str = ""


def lift_methods(node: ast.ClassDef, methods: list[ast.FunctionDef], taken: list[str], errors: Diagnostics) -> Lifts:
    lifts = Lifts([], {}, {}, {})
    for item in methods:
        if item.name == "__init__":
            continue
        if item.name.startswith("_") and item.name.endswith("_") and item.name not in KEPT_DUNDERS:
            raise refusal(item, node.name)
        names_taken(node, taken, item)
        taken.append(item.name)
        lift(node, item, method_kind(item, "an enum"), lifts, errors)
    return lifts


def lift(node: ast.ClassDef, item: ast.FunctionDef, kind: str, lifts: Lifts, errors: Diagnostics) -> None:
    original = item.name
    made = lifted(node, item, kind)
    errors.shown[made.name] = f"{node.name}.{original}"
    lifts.functions.append(made)
    if kind == "property":
        lifts.properties[original] = made.name
    else:
        lifts.statics[original] = made.name
    if kind == "method":
        lifts.methods[original] = made.name
    if original == "__str__":
        lifts.text = made.name


def refuse_text(node: ast.ClassDef, lifts: Lifts) -> None:
    kind = plain_enum_kind(node)
    if lifts.text and kind is not None and kind.prints_value:
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "`__str__` of a `StrEnum` or an `IntEnum` changes `print` but not an f-string field in CPython",
            help_only("derive from `Enum` alone, or show the member with its `.value`"),
        )


def lower_enum(node: ast.ClassDef, errors: Diagnostics) -> Lowered | None:
    found = class_members(node)
    if found is None:
        return None
    members, methods = found
    refuse_markers(members)
    kept, aliases = set_aside(members)
    names = [target_name(m) for m in kept]
    inits = [m for m in methods if m.name == "__init__"]
    lifts = lift_methods(node, methods, [*names, *aliases], errors)
    refuse_text(node, lifts)
    shown: tuple[str, ...] = ()
    if inits or any(not plain_value(m.value) for m in kept):
        shown = data_enum(node, kept, names, inits, lifts)
    node.body = [*node.body[: is_docstring(node.body[0])], *kept]
    value = lifts.properties.get("value", "")
    tool = ClassTools(lifts.methods, lifts.properties, aliases, lifts.statics, lifts.text, value, shown)
    written = tuple(aliases.get(target_name(m), target_name(m)) for m in members) if aliases else ()
    vars(node)["class_tools"] = replace(tool, written=written)
    return Lowered(Info(node.name, len(names), aliases, lifts.statics), lifts.functions)


def data_enum(
    node: ast.ClassDef, kept: list[ast.Assign], names: list[str], inits: list[ast.FunctionDef], lifts: Lifts
) -> tuple[str, ...]:
    if not only_enum(node):
        raise error_at(
            node, Code.INVALID_CLASS_DEFINITION, "only a plain `Enum` takes tuple, float or `__init__` values"
        )
    if any(called_name(m.value) == "auto" for m in kept):
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, "`auto()` cannot be mixed with values of a data enum")
    data = data_functions(node.name, names, [m.value for m in kept], init_of(inits[0]) if inits else None)
    distinct_members(names, [literal(m.value) for m in kept], kept)
    for field, made in data.fields.items():
        if field in lifts.properties:
            raise error_at(node, Code.NAME_CONFLICT, f"`{node.name}` has a property `{field}` and a field `{field}`")
        lifts.properties[field] = made
    for source in data.sources:
        lifts.functions += source_at(source, node)
    for k, m in enumerate(kept):
        m.value = placed(ast.Constant(k + 1), m.value)
    return data.shown


class Statics(Shadowing):
    def __init__(self, infos: dict[str, Info]) -> None:
        super().__init__()
        self.infos = infos

    def active(self, e: ast.expr) -> Info | None:
        name = self.visible(e, self.infos)
        return None if name is None else self.infos[name]

    def read_from(self, node: ast.Attribute | ast.Subscript) -> Info | None:
        self.generic_visit(node)
        return self.active(node.value) if isinstance(node.ctx, ast.Load) else None

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        info = self.read_from(node)
        if info is None:
            return node
        if node.attr in info.aliases:
            node.attr = info.aliases[node.attr]
        elif node.attr in info.statics:
            return loaded(info.statics[node.attr], node)
        return node


class Uses(Statics):
    def __init__(self, infos: dict[str, Info]) -> None:
        super().__init__(infos)
        self.needs: dict[str, set[str]] = {}

    def need(self, info: Info, helper: str, node: ast.expr, args: list[ast.expr]) -> ast.Call:
        self.needs.setdefault(info.name, set()).add(helper)
        return written_call(f"${info.name}__{helper}", args, node)

    def listed(self, e: ast.expr) -> ast.expr:
        return e if self.active(e) is None else called("list", [e], e)

    def visit_Starred(self, node: ast.Starred) -> ast.Starred:
        self.generic_visit(node)
        node.value = self.listed(node.value)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        name = node.func.attr if isinstance(node.func, ast.Attribute) else called_name(node)
        if name in READERS:
            node.args = [self.listed(e) for e in node.args]
        info = self.active(node.args[0]) if called_name(node) == "len" and len(node.args) == 1 else None
        if info is None or node.keywords:
            return node
        return placed(ast.Constant(info.size), node)

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        info = self.read_from(node)
        return node if info is None else self.need(info, "by_name", node, [node.slice])

    def visit_Compare(self, node: ast.Compare) -> ast.expr:
        self.generic_visit(node)
        op = node.ops[0]
        info = self.active(node.comparators[0]) if len(node.ops) == 1 else None
        if info is None or not isinstance(op, ast.In | ast.NotIn):
            return node
        call = self.need(info, "has", node, [node.left])
        return membership(op, call, node)


def helper_source(name: str, members: list[str], aliases: dict[str, str], helper: str) -> str:
    if helper == "has":
        return f"def ${name}__has(member: {name}) -> bool:\n    return True"
    lines = [f"def ${name}__by_name(name: str) -> {name}:"]
    for member, target in [*((m, m) for m in members), *aliases.items()]:
        lines += [f"    if name == {member!r}:", f"        return {name}.{target}"]
    return "\n".join([*lines, "    raise KeyError(name)"])


def helpers(node: ast.ClassDef, lowered: Lowered, wanted: set[str]) -> list[ast.stmt]:
    members = [target_name(m) for m in node.body if isinstance(m, ast.Assign)]
    made: list[ast.stmt] = []
    for helper in sorted(wanted):
        made += source_at(helper_source(node.name, members, lowered.info.aliases, helper), node)
    return made


def lower_enums(tree: ast.Module, errors: Diagnostics) -> None:
    known, lowered = len(errors.found), dict[str, Lowered]()
    for node in tree.body:
        with errors.within():
            made = lower_enum(node, errors) if isinstance(node, ast.ClassDef) and candidate(node) else None
            if isinstance(node, ast.ClassDef) and made is not None:
                lowered[node.name] = made
    errors.settle_after(known, tree)
    if not lowered:
        return
    uses = Uses({name: made.info for name, made in lowered.items()})
    visited = [(uses.visit(node), node) for node in tree.body]
    functions = {name: [uses.visit(f) for f in made.functions] for name, made in lowered.items()}
    body: list[ast.stmt] = []
    for done, original in visited:
        body.append(done)
        if is_class_in(original, lowered):
            body += functions[original.name]
            body += helpers(original, lowered[original.name], uses.needs.get(original.name, set()))
    tree.body = body

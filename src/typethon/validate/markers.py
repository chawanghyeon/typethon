import ast
import sys
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.function_names import UNKNOWN
from typethon.middle.special import SETTER
from typethon.middle.types import PARAMETER
from typethon.syntax.annotation_parts import named_base, type_names, unquoted
from typethon.syntax.astutil import in_library, in_order, placed, tree_text
from typethon.syntax.contracts import mode_of, written_contract
from typethon.syntax.declarations import decorated_by, field_name
from typethon.syntax.expressions import is_none, named
from typethon.syntax.new_nodes import assigning, loaded
from typethon.syntax.scopes import own_parameters
from typethon.syntax.walk import copied, walk
from typethon.validate.class_shape import attributes_of, changes_self, is_field, linear_order, members

MARKER_BASES = ("ABC", "Protocol")
UNIMPLEMENTED = "NotImplementedError"
SETTER_SELF = "inout[Self]"
PROTOCOL_BUILT = "Protocols cannot be instantiated"


@dataclass
class Markers:
    abstract: dict[str, tuple[str, ...]] = field(default_factory=dict)
    protocols: set[str] = field(default_factory=set)
    stubs: dict[str, set[str]] = field(default_factory=dict)
    implements: dict[str, list[ast.expr]] = field(default_factory=dict)
    erased: list[ast.expr] = field(default_factory=list)
    mixins: set[str] = field(default_factory=set)
    orders: dict[str, list[str]] = field(default_factory=dict)


@dataclass
class Own:
    abstract: set[str] = field(default_factory=set)
    concrete: set[str] = field(default_factory=set)
    stubs: set[str] = field(default_factory=set)


def abstract_message(cls: str, names: tuple[str, ...]) -> str:
    plural = "s" if len(names) > 1 else ""
    if sys.version_info < (3, 12):
        return f"Can't instantiate abstract class {cls} with abstract method{plural} {', '.join(names)}"
    quoted = ", ".join(f"'{name}'" for name in names)
    return f"Can't instantiate abstract class {cls} without an implementation for abstract method{plural} {quoted}"


def is_marker(base: ast.expr) -> bool:
    return named(base, MARKER_BASES)


def strip_marker_bases(node: ast.ClassDef, markers: Markers) -> str | None:
    for base in node.bases:
        if isinstance(base, ast.Subscript) and named(base.value, ("Protocol",)):
            raise error_at(
                base,
                Code.INVALID_CLASS_DEFINITION,
                "a generic protocol is not supported yet",
                help_only("write a protocol that names its types, or a generic function"),
            )
    marks = [b.id for b in node.bases if named(b, MARKER_BASES)]
    if len(marks) > 1:
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, "a class is an `ABC` or a `Protocol`, not both")
    markers.erased += [b for b in node.bases if is_marker(b)]
    node.bases = [b for b in node.bases if not is_marker(b)]
    return marks[0] if marks else None


def strip_protocol_bases(node: ast.ClassDef, markers: Markers) -> None:
    fits = [b for b in node.bases if named_base(b) in markers.protocols]
    if fits:
        node.bases = [b for b in node.bases if b not in fits]
        markers.implements[node.name] = fits


def check_protocol(node: ast.ClassDef, known: dict[str, ast.ClassDef], markers: Markers) -> None:
    for base in node.bases:
        name = named_base(base)
        if name not in markers.protocols or name not in known:
            raise error_at(base, Code.INVALID_CLASS_DEFINITION, "a protocol extends only other protocols")
    if node.decorator_list or node.keywords:
        raise error_at(node, Code.INVALID_CLASS_DEFINITION, "a protocol takes no decorator or keyword")


def member_name(item: ast.stmt) -> str | None:
    if isinstance(item, ast.FunctionDef):
        return item.name
    return field_name(item) if is_field(item) else None


def flatten_protocol(node: ast.ClassDef, known: dict[str, ast.ClassDef]) -> None:
    taken = {member_name(item) for item in node.body}
    for base in reversed(node.bases):
        name = named_base(base)
        assert name is not None
        extra = [copied(item) for item in known[name].body if member_name(item) not in taken]
        node.body = [*extra, *node.body]
        taken |= {member_name(item) for item in extra}
    node.bases = []


def inherited_names(mro: list[ast.ClassDef]) -> set[str]:
    return {name for cls in mro for name in members(cls)}


def constant_names(cls: ast.ClassDef) -> set[str]:
    return {name for _, _, name, _ in attributes_of(cls)}


def defining_class(mro: list[ast.ClassDef], name: str) -> str | None:
    return next((cls.name for cls in mro if name in members(cls) or name in constant_names(cls)), None)


def abstract_left(mro: list[ast.ClassDef], own: Own, markers: Markers) -> set[str]:
    names = set(own.abstract)
    for name in set().union(*(markers.abstract.get(cls.name, ()) for cls in mro)) - own.concrete - own.abstract:
        owner = defining_class(mro, name)
        if owner is not None and name in markers.abstract.get(owner, ()):
            names.add(name)
    return names


def filler(s: ast.stmt) -> bool:
    if isinstance(s, ast.Pass):
        return True
    return (
        isinstance(s, ast.Expr)
        and isinstance(s.value, ast.Constant)
        and (s.value.value is Ellipsis or isinstance(s.value.value, str))
    )


def unimplemented(s: ast.stmt) -> bool:
    if not isinstance(s, ast.Raise) or s.exc is None:
        return False
    raised = s.exc.func if isinstance(s.exc, ast.Call) else s.exc
    return named(raised, (UNIMPLEMENTED,))


def placeholder_body(item: ast.FunctionDef) -> bool:
    return len(item.body) == 1 and (filler(item.body[0]) or unimplemented(item.body[0]))


def hollow(item: ast.FunctionDef) -> bool:
    if len(item.body) != 1 or not filler(item.body[0]):
        return False
    at = item.body[0]
    if item.returns is not None and is_none(item.returns):
        item.body = [placed(ast.Pass(), at)]
        return False
    raised = ast.Raise(exc=placed(ast.Name(UNIMPLEMENTED, ast.Load()), at), cause=None)
    item.body = [placed(raised, at)]
    return True


def read_decorators(item: ast.FunctionDef, markers: Markers) -> tuple[bool, bool]:
    abstract = override = False
    kept: list[ast.expr] = []
    for i, deco in enumerate(item.decorator_list):
        if named(deco, ("abstractmethod",)):
            if i != len(item.decorator_list) - 1:
                raise error_at(
                    deco,
                    Code.INVALID_CLASS_DEFINITION,
                    "`@abstractmethod` is the decorator closest to `def`, below `@property`",
                )
            abstract = True
            markers.erased.append(deco)
        elif named(deco, ("override",)):
            override = True
            markers.erased.append(deco)
        else:
            kept.append(deco)
    item.decorator_list = kept
    return abstract, override


def property_getter(node: ast.ClassDef, item: ast.FunctionDef, owner: ast.expr) -> ast.FunctionDef | None:
    if not named(owner, (item.name,)):
        return None
    before = [m for m in node.body[: node.body.index(item)] if isinstance(m, ast.FunctionDef)]
    return next((m for m in before if m.name == item.name and decorated_by(m, "property")), None)


def check_setter(item: ast.FunctionDef, getter: ast.FunctionDef) -> None:
    args = item.args
    if not in_library(item):
        changes_self(item)
    receiver = args.args[0].annotation if args.args else None
    kept = receiver is not None and tree_text(receiver) != SETTER_SELF
    if len(args.args) != 2 or args.vararg or args.kwonlyargs or kept:
        raise error_at(
            item,
            Code.INVALID_CLASS_DEFINITION,
            "a setter takes `self` and the new value",
            help_only("write `def name(self, value: T) -> None`"),
        )
    if item.returns is not None and not is_none(item.returns):
        raise error_at(item.returns, Code.INVALID_RETURN_TYPE, "a setter returns None, as CPython ignores its result")
    if item.lineno > 0 and args.args[1].annotation is not None and getter.returns is not None:
        check_setter_type(args.args[1].annotation, getter.returns)


def check_setter_type(written: ast.expr, given: ast.expr) -> None:
    taken = written_contract(written)[1]
    known = not any(named(n, (UNKNOWN,)) for t in (taken, given) for n in walk(t))
    if known and tree_text(taken) != tree_text(given):
        message = f"the setter takes `{tree_text(taken)}`, but the property gives `{tree_text(given)}`"
        raise error_at(written, Code.INVALID_CLASS_DEFINITION, message)


def rename_setter(node: ast.ClassDef, item: ast.FunctionDef) -> None:
    deco = item.decorator_list[0] if item.decorator_list else None
    if not (isinstance(deco, ast.Attribute) and deco.attr == "setter"):
        return
    getter = property_getter(node, item, deco.value)
    if len(item.decorator_list) > 1 or getter is None:
        raise error_at(
            deco,
            Code.INVALID_CLASS_DEFINITION,
            "a setter is `@name.setter` on a method of that name, right after the `@property` it sets",
        )
    check_setter(item, getter)
    item.name = SETTER + item.name
    item.decorator_list = []


def require_abstractable(item: ast.FunctionDef, protocol: bool) -> None:
    what = "a protocol method" if protocol else "an abstract method"
    if item.name == "__init__" or not all(named(d, ("property",)) for d in item.decorator_list):
        raise error_at(
            item, Code.INVALID_CLASS_DEFINITION, f"{what} is a plain method or a `@property`, and not `__init__`"
        )
    if protocol and not placeholder_body(item):
        raise error_at(
            item,
            Code.INVALID_CLASS_DEFINITION,
            "a protocol method has no body of its own",
            help_only("write `...` as its body"),
        )


def marked_methods(node: ast.ClassDef, derived: bool, protocol: bool, inherited: set[str], markers: Markers) -> Own:
    own = Own(concrete=constant_names(node))
    for item in [i for i in node.body if isinstance(i, ast.FunctionDef)]:
        abstract, override = read_decorators(item, markers)
        rename_setter(node, item)
        if override and item.name not in inherited:
            raise error_at(
                item,
                Code.INVALID_CLASS_DEFINITION,
                f"`{item.name}` is marked `@override`, but no base class has a method of that name",
            )
        if abstract and not derived:
            raise error_at(
                item,
                Code.INVALID_CLASS_DEFINITION,
                "`@abstractmethod` is enforced only in a class based on `ABC`",
                help_only("add `ABC` to the bases of this class"),
            )
        if not (abstract or protocol):
            own.concrete.add(item.name)
            continue
        require_abstractable(item, protocol)
        if hollow(item):
            own.stubs.add(item.name)
        own.abstract.add(item.name)
    return own


def hides_setter(node: ast.ClassDef, mro: list[ast.ClassDef]) -> None:
    order, seen = [node, *mro], set[str]()
    for at, cls in enumerate(order if len(node.bases) > 1 else [node]):
        own, above = members(cls), inherited_names(order[at + 1 :])
        for name in [n for n in own if n not in seen]:
            if decorated_by(own[name], "property") and SETTER + name in above - own.keys():
                where = "here" if cls is node else f"in `{cls.name}`"
                raise error_at(
                    own[name] if cls is node else node.bases[0],
                    Code.INVALID_CLASS_DEFINITION,
                    f"`{name}` has no setter {where}, so CPython refuses `obj.{name} = value`, "
                    "though a base class has one",
                    None if cls is node else help_only("list the base with the setter first, or give both of them one"),
                )
        seen |= own.keys()


def reject_stub_super(node: ast.ClassDef, mro: list[ast.ClassDef], markers: Markers) -> None:
    for call in walk(node):
        if not (
            isinstance(call, ast.Attribute) and isinstance(call.value, ast.Call) and named(call.value.func, ("super",))
        ):
            continue
        owner = defining_class(mro, call.attr)
        if owner is not None and call.attr in markers.stubs.get(owner, set()):
            raise error_at(
                call,
                Code.INVALID_CALL,
                f"`{owner}.{call.attr}` has no body, so CPython's `super().{call.attr}()` gives None",
                help_only(f"give `{owner}.{call.attr}` a body, or do not call it"),
            )


def erase_markers(node: ast.ClassDef, known: dict[str, ast.ClassDef], markers: Markers) -> bool:
    mark = strip_marker_bases(node, markers)
    protocol = mark == "Protocol"
    if protocol:
        check_protocol(node, known, markers)
    else:
        strip_protocol_bases(node, markers)
    mro = linear_order(node, known)
    markers.orders[node.name] = [cls.name for cls in mro]
    derived = mark is not None or any(cls.name in markers.abstract for cls in mro)
    inherited = inherited_names(mro)
    own = marked_methods(node, derived, protocol, inherited, markers)
    hides_setter(node, mro)
    reject_stub_super(node, mro, markers)
    left = abstract_left(mro, own, markers)
    if derived:
        markers.abstract[node.name] = tuple(sorted(left))
    markers.stubs[node.name] = own.stubs
    if protocol:
        flatten_protocol(node, known)
        markers.protocols.add(node.name)
    return protocol


def bound_protocol(ann: ast.expr, protocols: set[str], type_vars: dict[str, ast.Assign]) -> ast.expr:
    inner = unquoted(ann)
    if isinstance(inner, ast.Subscript) and mode_of(inner) is not None:
        inner.slice = bound_protocol(inner.slice, protocols, type_vars)
        return inner
    if not named(inner, protocols):
        return ann
    name = f"{inner.id}{PARAMETER}{len(type_vars) + 1}"
    bound = ast.keyword("bound", loaded(inner.id, inner))
    call = ast.Call(loaded("TypeVar", inner), [placed(ast.Constant(name), inner)], [bound])
    assign = assigning(name, placed(call, inner), inner)
    ast.fix_missing_locations(assign)
    type_vars[name] = assign
    return loaded(name, inner)


def tested_names(func: ast.FunctionDef) -> set[str]:
    nodes = list(walk(func))
    tests = [n for n in nodes if isinstance(n, ast.Call) and named(n.func, ("isinstance",)) and n.args]
    values = [*(test.args[0] for test in tests), *(n.subject for n in nodes if isinstance(n, ast.Match))]
    return {value.id for value in values if isinstance(value, ast.Name)}


def protocol_parameters(func: ast.FunctionDef, protocols: set[str], type_vars: dict[str, ast.Assign]) -> None:
    tested = tested_names(func)
    for arg in [*func.args.args, *func.args.kwonlyargs]:
        if arg.annotation is not None and arg.arg not in tested:
            arg.annotation = bound_protocol(arg.annotation, protocols, type_vars)


def taking_protocols(classes: list[ast.ClassDef], protocols: set[str]) -> set[str]:
    written = [method for c in classes if c.name in protocols for method in members(c).values()]
    return {m.name for m in written if any(type_names(a.annotation) & protocols for a in own_parameters(m.args))}


def protocol_tests(tree: ast.Module, protocols: set[str]) -> list[ast.Name]:
    calls = [n for n in walk(tree) if isinstance(n, ast.Call) and named(n.func, ("isinstance",))]
    tests = [part for call in calls for part in call.args[1:]]
    tests += [n.cls for n in walk(tree) if isinstance(n, ast.MatchClass)]
    return in_order(n for test in tests for n in walk(test) if named(n, protocols))

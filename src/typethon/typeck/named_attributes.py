import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
from typethon.middle.program import FunctionValue, Rewrite
from typethon.middle.special import HAS_NOTES, NOTES
from typethon.middle.types import BFILE, EXCEPTION, FILE, JSONV, ClassT, DynT, Mode, Type, present, show
from typethon.syntax.astutil import operand_text, placed, source_text
from typethon.syntax.calls import calls_builtin
from typethon.syntax.expressions import named, string_literal
from typethon.syntax.names import is_dunder
from typethon.syntax.walk import walk
from typethon.typeck.constant_tests import quiet, without_test
from typethon.typeck.exception_values import OWNERS
from typethon.typeck.late_fields import asked_name
from typethon.typeck.lineage import ancestor_classes, extending, lineage, method_named, of_library_class
from typethon.typeck.method_calls import rewrite_as
from typethon.typeck.missing_members import kind_of
from typethon.typeck.places import function_attribute
from typethon.typeck.state import FnCtxt


def builtin_kinds(t: Type) -> tuple[type, ...]:
    kind = None if t in (JSONV, FILE, BFILE) else kind_of(t)
    return () if kind is None else (int, float) if kind is float else (kind,)


def has_member(cx: FnCtxt, e: ast.Call, name: str) -> bool:
    read = placed(ast.Attribute(e.args[0], name, ast.Load()), e.args[0])
    try:
        cx.enter.expr(cx, read, None, Mode.READ)
    except CompileError as error:
        if not error.diagnostics or any(d.code != Code.UNRESOLVED_ATTRIBUTE for d in error.diagnostics):
            raise
        return method_named(cx, cx.enter.expr(cx, e.args[0], None, Mode.READ), name) is not None
    return True


def topmost(cx: FnCtxt, held: list[str]) -> list[str]:
    return [c for c in held if not any(base in held for base in ancestor_classes(cx, c) if base != c)]


def subclasses_with(cx: FnCtxt, t: Type, name: str) -> list[str]:
    if t == EXCEPTION:
        thrown = [c for c, made in cx.classes.items() if made.thrown and name in made.fields]
        return [*(c for c in OWNERS.get(name, ()) if c != "SystemExit"), *topmost(cx, thrown)]
    if not isinstance(t, ClassT | DynT):
        return []
    lower = [c for c in cx.classes if c != t.name and t.name in ancestor_classes(cx, c)]
    return topmost(cx, [c for c in lower if name in cx.classes[c].fields or method_named(cx, DynT(c), name)])


def tested(cx: FnCtxt, e: ast.Call, name: str, held: str) -> Fix:
    shown, obj = cx.errors.show(held), source_text(e.args[0])
    test = f"isinstance({obj}, {shown})"
    text = test if len(e.args) == 2 else f"{obj}.{name} if {test} else {source_text(e.args[2])}"
    module = shown.rpartition(".")[0]
    imports = ((module, ""),) if module else ()
    if not all(map(quiet, (e.args[0], *e.args[2:]))):
        return help_only(f"test its class: `{text}`")
    return Fix(f"test its class: `{text}`", Applicability.UNSAFE, (replaced(e, enclosing(e, text)),), imports)


def enclosing(e: ast.Call, text: str) -> str:
    return f"({text})" if len(e.args) == 3 else text


def stores_name(n: ast.AST, name: str) -> bool:
    if isinstance(n, ast.Call) and calls_builtin(n, "setattr") and len(n.args) > 1:
        return string_literal(n.args[1]) in (name, None)
    return isinstance(n, ast.Attribute) and isinstance(n.ctx, ast.Store) and n.attr == name


def on_itself(n: ast.AST) -> bool:
    return isinstance(n, ast.Attribute) and named(n.value, ("self",))


def whole_class(cx: FnCtxt, t: Type) -> str | None:
    if not isinstance(t, ClassT | DynT) or t.name not in cx.classes:
        return None
    above = lineage(cx, t.name)
    return None if any(of_library_class(cx, c) or c in cx.module.thrown.bases for c in above) else t.name


def set_later(cx: FnCtxt, t: Type, name: str) -> bool:
    cls = whole_class(cx, t)
    if cls is None or is_dunder(name):
        return False
    family = {cx.errors.show(c) for c in (*lineage(cx, cls), *extending(cx, cls))}
    nodes = cx.errors.written_nodes()
    others = [c for c in nodes if isinstance(c, ast.ClassDef) and c.name not in family]
    apart = {n for c in others for n in walk(c) if on_itself(n)}
    return any(stores_name(n, name) for n in nodes if n not in apart)


def lacks_name(cx: FnCtxt, t: Type, name: str) -> Fix | None:
    absent = {hasattr(kind, name) for kind in builtin_kinds(t)} == {False}
    if absent or (whole_class(cx, t) is not None and not is_dunder(name)):
        return None
    return help_only(f"typethon has no `{name}` here, though CPython may have one: write the code without the test")


def without_name(cx: FnCtxt, e: ast.Call, t: Type, name: str, held: bool) -> Fix | None:
    if not quiet(e.args[0]):
        return None
    unsure = None if held else lacks_name(cx, t, name)
    if unsure is not None:
        return unsure
    if len(e.args) == 2:
        return without_test(cx, e, held)
    text = f"{operand_text(e.args[0])}.{name}" if held else operand_text(e.args[2])
    if held and not quiet(e.args[2]):
        return help_only(f"write `{text}`, after `{source_text(e.args[2])}` if what that does is needed")
    return Fix(f"write `{text}`", Applicability.SAFE, (replaced(e, text),))


def thrown(cx: FnCtxt, t: Type) -> bool:
    return t == EXCEPTION or (isinstance(t, ClassT | DynT) and t.name in cx.module.thrown.bases)


def asked_early(e: ast.Call, t: Type, name: str) -> CompileError:
    message = f"whether {show(t)} has a `{name}` depends on when it is asked: `__init__` does not set it"
    advice = f"assign `self.{name}` in `__init__` first, as `None`, and test that in place of `{source_text(e.func)}`"
    return error_at(e, Code.UNSUPPORTED_SYNTAX, message, help_only(advice))


def asked_notes(cx: FnCtxt, e: ast.Call) -> Type:
    held = placed(ast.Attribute(e.args[0], HAS_NOTES, ast.Load()), e)
    if len(e.args) == 2:
        cx.enter.expr(cx, held, None, Mode.READ)
        return rewrite_as(cx, e, Rewrite(held))
    if isinstance(e.args[2], ast.Tuple) and not e.args[2].elts:
        empty = Fix("write `[]`, as the notes are a list", Applicability.UNSAFE, (replaced(e.args[2], "[]"),))
        raise error_at(e.args[2], Code.UNSUPPORTED_SYNTAX, "the notes of an exception are a list, not a tuple", empty)
    given = placed(ast.Attribute(cx.bindings.copied(e.args[0]), NOTES, ast.Load()), e)
    either = placed(ast.IfExp(held, given, e.args[2]), e)
    cx.enter.expr(cx, either, None, Mode.READ)
    return rewrite_as(cx, e, Rewrite(either))


def named_attribute(cx: FnCtxt, e: ast.Call) -> Type | None:
    name = asked_name(e)
    if name is None or not name.isidentifier():
        return None
    t = cx.enter.expr(cx, e.args[0], None, Mode.READ)
    if name == NOTES and thrown(cx, t):
        if not quiet(e.args[0]):
            message = f"`{source_text(e.func)}` reads the notes of an exception that has a name"
            raise error_at(e, Code.UNSUPPORTED_SYNTAX, message, help_only("keep the exception in a variable first"))
        return asked_notes(cx, e)
    if present(t) == JSONV:
        message = "an `Any` holds a JSON value, so what it has is not known when the program compiles"
        asked = help_only(f"test what it holds, as `isinstance({source_text(e.args[0])}, dict)`")
        raise error_at(e, Code.UNSUPPORTED_SYNTAX, message, asked)
    held = {hasattr(kind, name) for kind in builtin_kinds(t)} == {True} or has_member(cx, e, name)
    if isinstance(e.args[0], FunctionValue) and not held:
        raise function_attribute(e, e.args[0], name)
    lower = [] if held else subclasses_with(cx, t, name)
    if len(lower) > 1:
        return None
    if not held and not lower and set_later(cx, t, name):
        raise asked_early(e, t, name)
    fix = tested(cx, e, name, lower[0]) if lower else without_name(cx, e, t, name, held)
    what = "an exception" if t == EXCEPTION else show(t)
    known = f"only `{cx.errors.show(lower[0])}` has one" if lower else "it has one" if held else "it has none"
    message = f"whether {what} has a `{name}` is known when the program compiles: {known}"
    raise error_at(e, Code.UNSUPPORTED_SYNTAX, message, fix)

import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.program import Func
from typethon.middle.special import ARGS_FORM, ARGS_TEXT, family, shown_by_class, shown_with
from typethon.middle.types import BoxFnT, ClassT, DynT, EitherT, OptT, TaskT, Type, UnionT, components, show
from typethon.syntax.astutil import placed, relocated
from typethon.syntax.new_nodes import called, joined_text
from typethon.typeck.arguments import read_again
from typethon.typeck.lineage import from_library, method_named
from typethon.typeck.state import FnCtxt
from typethon.typeck.variables import CLASS_PATH, is_type_call
from typethon.typeck.written_reprs import written_repr


def compares_apart(cx: FnCtxt, name: str, base: str) -> bool:
    own = cx.funcs.get(f"{name}.__eq__")
    if cx.funcs.get(f"{base}.__eq__") is None:
        return own is not None and shown_by_class(cx.funcs, cx.classes, base, "eq")
    return own is None or own.node not in cx.copies


def one_equality(cx: FnCtxt, t: Type, node: ast.expr) -> None:
    if not isinstance(t, DynT):
        return
    for name in family(cx.classes, t):
        if name != t.name and compares_apart(cx, name, t.name):
            raise error_at(
                node,
                Code.SUBCLASS_AS_BASE,
                f"`{name}` compares its objects by another `__eq__` than `{t.name}`, and CPython picks one of "
                "the two by the classes of both objects",
                help_only(f"let `{name}` inherit `__eq__`, or compare the fields"),
            )


def reject_either(t: Type, node: ast.expr) -> None:
    if isinstance(t, EitherT):
        message = f"typethon keeps a `{show(t)}` as its text, so it cannot tell which of the two CPython would show"
        raise error_at(node, Code.INVALID_ARGUMENT_TYPE, message, help_only("show `str(path)`"))


def runs_unasked(cx: FnCtxt, method: Func | None, node: ast.expr) -> Func | None:
    if method is not None and from_library(cx, method):
        cx.shown_with[method.name, node] = cx.func
        if cx.trying is not None:
            cx.trying.add(method.name)
    return method


def has_equality(cx: FnCtxt, t: Type, node: ast.expr) -> bool:
    return runs_unasked(cx, method_named(cx, t, "__eq__"), node) is not None


def compared_as_base(cx: FnCtxt, t: DynT, node: ast.expr) -> None:
    one_equality(cx, t, node)
    if method_named(cx, t, "__eq__") is not None:
        cx.virtual.setdefault((t.name, "__eq__"), node)


def plain_class(cx: FnCtxt, t: Type, node: ast.expr, kind: str = "repr") -> str | None:
    work, seen = [(t, kind)], set()
    while work:
        t, kind = work.pop()
        if isinstance(t, BoxFnT | TaskT):
            if kind != "eq":
                return show(t)
            continue
        if kind == "repr":
            reject_either(t, node)
        inner = "eq" if kind == "eq" else "repr"
        work += [(c, kind if isinstance(t, OptT | UnionT) else inner) for c in components(t)]
        if isinstance(t, DynT):
            cx.shown_dyn.setdefault((t.name, kind), node)
            if kind == "eq":
                compared_as_base(cx, t, node)
        named = isinstance(t, ClassT) or (isinstance(t, DynT) and not cx.classes[t.name].protocol)
        if named and isinstance(t, ClassT | DynT) and (t.name, kind) not in seen:
            seen.add((t.name, kind))
            cx.shown_classes |= {t.name} if kind != "eq" else set()
            if not shown_by_class(cx.funcs, cx.classes, t.name, kind):
                return t.name
            method = runs_unasked(cx, shown_with(cx.funcs, t.name, kind), node)
            if method is None:
                left = cx.classes[t.name].uncompared if kind == "eq" else cx.classes[t.name].unshown
                work += [(ft, inner) for fn, ft in cx.classes[t.name].fields.items() if fn not in left]
    return None


def refuse_unusable(cx: FnCtxt) -> None:
    for (name, node), func in cx.shown_with.items():
        if name in cx.unusable and name not in cx.checked and (func is None or func.name in cx.checked):
            why = cx.unusable[name]
            note = None if func is None else cx.copies.get(func.node)
            with cx.errors.within(None if func is None else func.node, note):
                raise error_at(node, why.code, why.message, why.fix)


def require_shown(cx: FnCtxt, t: Type, node: ast.expr, code: Code, kind: str = "str") -> None:
    name = plain_class(cx, t, node, kind)
    if name is not None:
        fix = None if name.startswith(("Callable[", "asyncio.Task[")) else written_repr(cx, name)
        raise error_at(node, code, f"cannot show `{name}`: CPython prints its address", fix)


def args_shown(cx: FnCtxt, e: ast.expr) -> ast.expr | None:
    if is_type_call(cx, e):
        return joined_text(["<class '", placed(ast.Attribute(e, CLASS_PATH, ast.Load()), e), "'>"], e)
    if not isinstance(e, ast.Attribute) or e.attr != "args" or not isinstance(e.value, ast.Name):
        return None
    var = cx.current().vars.get(cx.bindings.key(e.value))
    t = None if var is None else var.type
    if not isinstance(t, ClassT) or method_named(cx, t, e.attr) is not None:
        return None
    if ARGS_FORM not in cx.classes[t.name].fields or e.attr in cx.classes[t.name].fields:
        return None
    owner = e.value

    def part(name: str) -> ast.expr:
        return ast.Attribute(read_again(cx, owner), name, ast.Load())

    def unless(form: str, text: ast.expr, otherwise: ast.expr) -> ast.expr:
        return ast.IfExp(ast.Compare(part(ARGS_FORM), [ast.Eq()], [ast.Constant(form)]), text, otherwise)

    shown = ast.FormattedValue(called("repr", [part(ARGS_TEXT)], e), -1, None)
    one = ast.JoinedStr([ast.Constant("("), shown, ast.Constant(",)")])
    return relocated(unless("*", part(ARGS_TEXT), unless("", one, part(ARGS_FORM))), e)

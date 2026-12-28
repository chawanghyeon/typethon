import ast
from collections.abc import Container

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Fix,
    error_at,
    help_only,
    replaced,
)
from typethon.middle.function_names import UNKNOWN
from typethon.syntax.annotation_parts import subscripts, unquoted
from typethon.syntax.astutil import is_coroutine, placed, source_text
from typethon.syntax.call_effects import QUIET_METHODS, Effects
from typethon.syntax.expressions import access_path, changes_part, is_none, named
from typethon.syntax.flow import has_yield
from typethon.syntax.needless_locks import last_name
from typethon.syntax.statements import assigned_name, assigned_value, is_docstring
from typethon.syntax.walk import Transformer, own_nodes, walk
from typethon.validate.markers import placeholder_body

GENERATOR_FORMS = {"Generator": ("Iterator", 3), "AsyncGenerator": ("AsyncIterator", 2)}
ITERATORS = {False: "Iterator", True: "AsyncIterator"}
LOOPS = ("iter", "map", "filter", "zip", "enumerate", "reversed", "range")
DICT_VIEWS = ("items", "keys", "values")
GENERATORS = {False: "Generator", True: "AsyncGenerator"}
TABLES = (ast.List, ast.Dict, ast.Set, ast.ListComp, ast.DictComp, ast.SetComp)
COPIES = ("dict", "frozenset", "list", "set", "sorted", "tuple")
EAGER = frozenset({*LOOPS, *COPIES, "abs", "bool", "len", "repr", "str"})
FILLS = ("add", "append", "extend", "insert", "reverse", "setdefault", "sort", "update")


def gives_result(form: str, parts: list[ast.expr]) -> bool:
    return form == "Generator" and len(parts) == 3 and is_none(parts[1]) and not is_none(parts[2])


class GeneratorTypes(Transformer):
    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        self.generic_visit(node)
        form = next((n for n in GENERATOR_FORMS if named(node.value, (n,))), None)
        if form is None:
            return node
        iterator, size = GENERATOR_FORMS[form]
        parts = subscripts(node)
        if gives_result(form, parts):
            return node
        if len(parts) not in (1, size):
            sent = ", None" * (size - 1)
            advice = help_only(f"write `{form}[T{sent}]` or `{iterator}[T]`")
            raise error_at(node, Code.INVALID_TYPE_FORM, f"`{form}` takes 1 or {size} types here", advice)
        if len(parts) > 1 and not is_none(parts[1]):
            fix = Fix("write `None` for what it is sent", Applicability.UNSAFE, (replaced(parts[1], "None"),))
            raise error_at(parts[1], Code.INVALID_TYPE_FORM, "a generator here takes nothing through `send`", fix)
        return placed(ast.Subscript(placed(ast.Name(iterator, ast.Load()), node.value), parts[0], ast.Load()), node)


def iterated_type(returns: ast.expr | None, asynchronous: bool = False) -> ast.expr | None:
    if not isinstance(returns, ast.Subscript):
        return None
    if named(returns.value, (ITERATORS[asynchronous],)):
        return returns.slice
    return subscripts(returns)[0] if named(returns.value, (GENERATORS[asynchronous],)) else None


def result_part(returns: ast.expr) -> ast.expr | None:
    if not isinstance(returns, ast.Subscript) or not named(returns.value, ("Generator",)):
        return None
    parts = subscripts(returns)
    return parts[2] if gives_result("Generator", parts) else None


def yields(node: ast.FunctionDef) -> bool:
    return has_yield(own_nodes(node))


WIDER_ITERATORS = ("Iterable", "Generator", "AsyncIterable", "AsyncGenerator")


def yielded_part(returns: ast.expr) -> ast.expr:
    if not isinstance(returns, ast.Subscript) or not named(returns.value, WIDER_ITERATORS):
        return returns
    given = returns.slice
    return given.elts[0] if isinstance(given, ast.Tuple) and given.elts else given


def returns_itself(node: ast.FunctionDef) -> bool:
    given = [n.value for n in own_nodes(node) if isinstance(n, ast.Return)]
    receiver = [a.arg for a in node.args.args[:1]]
    ends = isinstance(node.body[-1], ast.Return) and len(given) == 1 and named(given[0], receiver)
    return node.name == "__iter__" and ends and not yields(node)


def plain(e: ast.expr) -> bool:
    if isinstance(e, ast.Call):
        looped = named(e.func, LOOPS) or (isinstance(e.func, ast.Attribute) and e.func.attr in DICT_VIEWS)
        parts = [
            *e.args,
            *(kw.value for kw in e.keywords),
            *([e.func.value] if isinstance(e.func, ast.Attribute) else []),
        ]
        return looped and all(map(plain, parts))
    if isinstance(e, ast.Attribute):
        return plain(e.value)
    if isinstance(e, ast.Subscript):
        return plain(e.value) and plain(e.slice)
    return isinstance(e, ast.Name | ast.Constant | ast.Lambda)


def given_iterator(node: ast.FunctionDef) -> ast.expr | None:
    last = node.body[-1]
    value = last.value if isinstance(last, ast.Return) else None
    return None if value is None or yields(node) or is_coroutine(node) else value


def gives_iterator(node: ast.FunctionDef) -> bool:
    value = given_iterator(node)
    if value is None or not all(map(is_docstring, node.body[:-1])):
        return False
    if isinstance(value, ast.GeneratorExp):
        return plain(value.generators[0].iter)
    return isinstance(value, ast.Call) and named(value.func, LOOPS) and plain(value)


def range_returned(node: ast.FunctionDef) -> bool:
    value = given_iterator(node)
    return isinstance(value, ast.Call) and named(value.func, ("range",))


def yield_returned_items(tree: ast.Module) -> None:
    for node in walk(tree):
        if not isinstance(node, ast.FunctionDef) or not gives_iterator(node):
            continue
        if range_returned(node) if node.returns is None else iterated_type(unquoted(node.returns)) is None:
            continue
        last = node.body[-1]
        assert isinstance(last, ast.Return) and last.value is not None
        node.body[-1] = placed(ast.Expr(placed(ast.YieldFrom(last.value), last)), last)


def own_tables(node: ast.FunctionDef) -> set[str]:
    made = [s for s in own_nodes(node) if isinstance(assigned_value(s), TABLES)]
    return {name for s in made if (name := assigned_name(s)) is not None}


def shows_when_run(n: ast.AST, own: set[str], known: Container[str]) -> bool:
    if isinstance(n, ast.Call):
        name = last_name(n.func) or ""
        if not isinstance(n.func, ast.Attribute):
            return name not in known and name not in EAGER
        return name not in known and name not in QUIET_METHODS and not (name in FILLS and named(n.func.value, own))
    if changes_part(n):
        return not named(access_path(n)[0], own)
    return isinstance(n, ast.Raise | ast.Assert | ast.Global | ast.Nonlocal | ast.Await)


def runs_unseen(tree: ast.Module, node: ast.FunctionDef, value: ast.expr) -> bool:
    effects, own = Effects(tree, node), own_tables(node)
    known = set(effects.bodies)
    functions = [f for f in walk(tree) if isinstance(f, ast.FunctionDef)]
    started = {f.name for f in functions if not yields(f)}
    for name in {f.name for f in functions if yields(f)} - started:
        del effects.bodies[name]
    return not any(shows_when_run(n, own, known) for n in effects.reached([*node.body[:-1], value]))


def without_yield(tree: ast.Module, node: ast.FunctionDef, returns: ast.expr, item: ast.expr) -> CompileError:
    value, last = given_iterator(node), node.body[-1]
    advice: Fix = help_only("an iterator comes only from calling a function that yields")
    if value is not None and sum(isinstance(n, ast.Return) for n in own_nodes(node)) == 1:
        whole = isinstance(value, ast.Call) and named(value.func, ("iter",)) and len(value.args) == 1
        line = f"yield from {source_text(value.args[0] if whole else value)}"
        listed = f"return a list, as in `-> list[{source_text(item)}]`"
        advice = help_only(f"{listed}: with `{line}` the call runs nothing until the first item is read")
        if runs_unseen(tree, node, value):
            advice = Fix(f"write `{line}`", Applicability.UNSAFE, (replaced(last, line),))
    message = f"`{node.name}` returns an iterator but has no `yield`"
    return error_at(returns, Code.INVALID_GENERATOR, message, advice)


OTHER_ENDS = (returns_itself, placeholder_body, gives_iterator)


def validate_generator(tree: ast.Module, node: ast.FunctionDef, names: set[str]) -> None:
    returns = node.returns
    if returns is None or named(returns, (UNKNOWN,)):
        return
    asynchronous = is_coroutine(node)
    iterator = ITERATORS[asynchronous]
    item = iterated_type(unquoted(returns), asynchronous)
    if item is not None and not yields(node) and not any(ends(node) for ends in OTHER_ENDS):
        raise without_yield(tree, node, returns, item)
    if item is not None or not yields(node):
        return
    edit = replaced(returns, f"{iterator}[{source_text(yielded_part(returns))}]")
    needs = () if iterator in names else (("collections.abc", iterator),)
    fix = Fix(f"annotate it `{iterator}[...]` of the type it yields", Applicability.UNSAFE, (edit,), needs)
    what = "an async iterator" if asynchronous else "an iterator"
    raise error_at(returns, Code.INVALID_GENERATOR, f"`{node.name}` has `yield`, so calling it gives {what}", fix)

import ast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only
from typethon.middle.natives import PREFIX
from typethon.syntax.astutil import placed
from typethon.syntax.calls import method_call, starred
from typethon.syntax.import_forms import (
    dropped_imports,
    imports_module,
    module_reads,
    reads_module,
    unfold_imports,
)
from typethon.syntax.names import names_of
from typethon.syntax.new_nodes import assigning, called, called_method, constants_at, loaded
from typethon.syntax.rebinding import blocks
from typethon.syntax.walk import Transformer, check_items, children, visit_items

MODULE = "contextlib"
FORMS = ("suppress", "nullcontext", "closing", "redirect_stdout", "redirect_stderr")
KEPT = ("contextmanager", "asynccontextmanager", "aclosing")
ABSTRACT = ("AbstractContextManager", "AbstractAsyncContextManager")
ANY_MANAGER = "a `with` calls the methods of one class, which is known when the program is compiled"
MANAGER_FIX = help_only(
    "leave it out of the bases of a class that has `__enter__` and `__exit__`; as a result, name that class, or write "
    "the function with `@contextmanager` and `-> Iterator[T]`, or `@asynccontextmanager` and `-> AsyncIterator[T]`"
)
REDIRECT_BEGIN = f"{PREFIX}fs_redirect_begin"
REDIRECT_TAKEN = f"{PREFIX}fs_redirect_taken"
REDIRECT_END = f"{PREFIX}fs_redirect_end"
STDERR_ADVICE = "write the text with `print(..., file=buffer)` where it is produced"
ONLY_WITH = "works only as the manager of a `with`, where typethon knows when it ends"


def form_of(e: ast.expr) -> str | None:
    found = method_call(e)
    if found is None or not reads_module(found[1].value, MODULE) or found[1].attr not in FORMS:
        return None
    return found[1].attr


def one_argument(call: ast.Call, name: str) -> ast.expr:
    if len(call.args) != 1:
        raise error_at(call, Code.INVALID_ARGUMENTS, f"`{name}` takes one argument")
    return call.args[0]


def no_target(call: ast.Call, target: ast.expr | None, name: str) -> None:
    if target is not None:
        raise error_at(call, Code.INVALID_ARGUMENTS, f"`{name}(...)` gives nothing to `as`")


class Forms(Transformer):
    def __init__(self) -> None:
        self.count = 0
        self.kept: set[str] = set()
        self.redirected: set[ast.stmt] = set()

    def fresh(self) -> str:
        self.count += 1
        return f"$with{self.count}"

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if reads_module(node.value, MODULE) and node.attr in KEPT and isinstance(node.ctx, ast.Load):
            self.kept.add(node.attr)
            return loaded(node.attr, node)
        return node

    def visit_With(self, node: ast.With) -> list[ast.stmt]:
        self.generic_visit(node)
        return self.wrapped(node, node.items, node.body)

    def wrapped(self, at: ast.stmt, items: list[ast.withitem], body: list[ast.stmt]) -> list[ast.stmt]:
        index = next((i for i, item in enumerate(items) if form_of(item.context_expr) is not None), None)
        if index is None:
            return [placed(ast.With(items, body), at)] if items else body
        made = self.lowered(items[index], self.wrapped(at, items[index + 1 :], body))
        return [placed(ast.With(items[:index], made), at)] if index else made

    def lowered(self, item: ast.withitem, inner: list[ast.stmt]) -> list[ast.stmt]:
        call, name = item.context_expr, form_of(item.context_expr)
        assert isinstance(call, ast.Call)
        if call.keywords or starred(call.args):
            raise error_at(call, Code.INVALID_ARGUMENTS, f"`{name}` takes its arguments written out")
        return getattr(self, f"with_{name}")(call, item.optional_vars, inner)

    def with_suppress(self, call: ast.Call, target: ast.expr | None, inner: list[ast.stmt]) -> list[ast.stmt]:
        no_target(call, target, "suppress")
        if not call.args:
            return inner
        caught = call.args[0] if len(call.args) == 1 else placed(ast.Tuple(list(call.args), ast.Load()), call)
        handler = placed(ast.ExceptHandler(type=caught, name=None, body=[placed(ast.Pass(), call)]), call)
        return [placed(ast.Try(body=inner, handlers=[handler], orelse=[], finalbody=[]), call)]

    def with_nullcontext(self, call: ast.Call, target: ast.expr | None, inner: list[ast.stmt]) -> list[ast.stmt]:
        if len(call.args) > 1:
            raise error_at(call, Code.INVALID_ARGUMENTS, "`nullcontext` takes at most one argument")
        value = call.args[0] if call.args else None
        if target is None:
            first = [placed(ast.Expr(value), call)] if value is not None and children(value) else []
            return [*first, *inner]
        if value is None or not isinstance(target, ast.Name):
            raise error_at(call, Code.INVALID_ARGUMENTS, "`nullcontext() as name` gives None, which has no type here")
        return [placed(ast.Assign([target], value), call), *inner]

    def bound(self, call: ast.Call, value: ast.expr, target: ast.expr | None) -> tuple[str, list[ast.stmt]]:
        if target is not None and not isinstance(target, ast.Name):
            raise error_at(call, Code.INVALID_ARGUMENTS, "a manager of `contextlib` gives one name to `as`")
        if target is None and isinstance(value, ast.Name):
            return value.id, []
        name = target.id if isinstance(target, ast.Name) else self.fresh()
        return name, [assigning(name, value, call)]

    def with_closing(self, call: ast.Call, target: ast.expr | None, inner: list[ast.stmt]) -> list[ast.stmt]:
        return self.ended(call, target, inner, "closing", ("close", []))

    def ended(
        self,
        call: ast.Call,
        target: ast.expr | None,
        inner: list[ast.stmt],
        form: str,
        end: tuple[str, list[ast.expr]],
    ) -> list[ast.stmt]:
        name, before = self.bound(call, one_argument(call, form), target)
        last = placed(ast.Expr(called_method(loaded(name, call), *end, call)), call)
        return [*before, placed(ast.Try(body=inner, handlers=[], orelse=[], finalbody=[last]), call)]

    def with_redirect_stdout(self, call: ast.Call, target: ast.expr | None, inner: list[ast.stmt]) -> list[ast.stmt]:
        begin = placed(ast.Expr(called(REDIRECT_BEGIN, [], call)), call)
        given = [e.id for e in (target, *call.args) if isinstance(e, ast.Name)]
        body = self.handed_on(inner, given, call) if given else inner
        end: tuple[str, list[ast.expr]] = ("write", [called(REDIRECT_END, [], call)])
        *before, guarded = self.ended(call, target, body, "redirect_stdout", end)
        self.redirected.add(guarded)
        return [*before, begin, guarded]

    def handed_on(self, body: list[ast.stmt], given: list[str], call: ast.Call) -> list[ast.stmt]:
        out: list[ast.stmt] = []
        for at, stmt in enumerate(body):
            redirects = not self.redirected.isdisjoint(body[at + 1 : at + 2])
            uses = any(names_of(body[at : at + 2] if redirects else [stmt], name) for name in given)
            if uses and stmt not in self.redirected:
                out += self.written(given[0], call)
                self.hand_on_inside(stmt, given, call)
            out.append(stmt)
        return out

    def hand_on_inside(self, stmt: ast.stmt, given: list[str], call: ast.Call) -> None:
        if isinstance(stmt, ast.FunctionDef | ast.AsyncFunctionDef | ast.ClassDef):
            return
        for block in blocks(stmt):
            block[:] = self.handed_on(block, given, call)
        if isinstance(stmt, ast.While) and any(names_of([stmt.test], name) for name in given):
            stmt.body += self.written(given[0], call)

    def written(self, name: str, call: ast.Call) -> list[ast.stmt]:
        held = self.fresh()
        some = placed(ast.Compare(loaded(held, call), [ast.NotEq()], constants_at([""], call)), call)
        write = placed(ast.Expr(called_method(loaded(name, call), "write", [loaded(held, call)], call)), call)
        taken = assigning(held, called(REDIRECT_TAKEN, [], call), call)
        return [taken, placed(ast.If(some, [write], []), call)]

    def with_redirect_stderr(self, call: ast.Call, target: ast.expr | None, inner: list[ast.stmt]) -> list[ast.stmt]:
        raise error_at(call, Code.UNSUPPORTED_SYNTAX, "`redirect_stderr` is not supported", help_only(STDERR_ADVICE))


def check_reads(stmt: ast.stmt) -> None:
    for node in module_reads(stmt, MODULE):
        found = f"contextlib.{node.attr}"
        if node.attr in FORMS:
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, f"`{found}` {ONLY_WITH}")
        if node.attr in ABSTRACT:
            raise error_at(node, Code.UNRESOLVED_IMPORT, f"typethon has no `{found}`: {ANY_MANAGER}", MANAGER_FIX)
        raise error_at(node, Code.UNRESOLVED_IMPORT, f"typethon has no `{found}`")


def lower_contextlib(tree: ast.Module, errors: Diagnostics) -> None:
    if not imports_module(tree, MODULE):
        return
    unfold_imports(tree, MODULE, (*FORMS, *ABSTRACT), errors)
    forms = Forms()
    visit_items(tree, forms.visit, errors)
    check_items(tree, check_reads, errors)
    dropped = dropped_imports(tree, MODULE)
    if forms.kept and dropped is not None:
        start, anchor = dropped
        names = [placed(ast.alias(n), anchor) for n in sorted(forms.kept)]
        tree.body.insert(start, placed(ast.ImportFrom(MODULE, names, 0), anchor))

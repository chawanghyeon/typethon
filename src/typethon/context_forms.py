import ast

from typethon.astutil import (
    assigned,
    called,
    called_method,
    loaded,
    method_call,
    named,
    part_of,
    placed,
    starred,
)
from typethon.codes import Code
from typethon.errors import error_at, help_only
from typethon.fs import HIDDEN
from typethon.import_forms import imports_module, module_reads, plain_import, unfold_imports

MODULE = "contextlib"
FORMS = ("suppress", "nullcontext", "closing", "redirect_stdout", "redirect_stderr")
KEPT = ("contextmanager", "asynccontextmanager", "aclosing")
IO = "io"
BUFFER_CLASSES = ("StringIO", "BytesIO")
TYPING_BUFFERS = {"TextIO": "StringIO", "BinaryIO": "BytesIO"}
REDIRECT_BEGIN = f"{HIDDEN}redirect_begin"
REDIRECT_END = f"{HIDDEN}redirect_end"
STDERR_ADVICE = "write the text with `print(..., file=buffer)` where it is produced"
ONLY_WITH = "works only as the manager of a `with`, where typethon knows when it ends"


def form_of(e: ast.expr) -> str | None:
    found = method_call(e)
    if found is None or not named(found[1].value, (MODULE,)) or found[1].attr not in FORMS:
        return None
    return found[1].attr


def one_argument(call: ast.Call, name: str) -> ast.expr:
    if len(call.args) != 1:
        raise error_at(call, Code.INVALID_ARGUMENTS, f"`{name}` takes one argument")
    return call.args[0]


def no_target(call: ast.Call, target: ast.expr | None, name: str) -> None:
    if target is not None:
        raise error_at(call, Code.INVALID_ARGUMENTS, f"`{name}(...)` gives nothing to `as`")


class Forms(ast.NodeTransformer):
    def __init__(self) -> None:
        self.count = 0
        self.kept: set[str] = set()

    def fresh(self) -> str:
        self.count += 1
        return f"$with{self.count}"

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if named(node.value, (MODULE,)) and node.attr in KEPT and isinstance(node.ctx, ast.Load):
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
            return [*([placed(ast.Expr(value), call)] if isinstance(value, ast.Call) else []), *inner]
        if value is None or not isinstance(target, ast.Name):
            raise error_at(call, Code.INVALID_ARGUMENTS, "`nullcontext() as name` gives None, which has no type here")
        return [placed(ast.Assign([target], value), call), *inner]

    def bound(self, call: ast.Call, value: ast.expr, target: ast.expr | None) -> tuple[str, list[ast.stmt]]:
        if target is not None and not isinstance(target, ast.Name):
            raise error_at(call, Code.INVALID_ARGUMENTS, "a manager of `contextlib` gives one name to `as`")
        if target is None and isinstance(value, ast.Name):
            return value.id, []
        name = target.id if isinstance(target, ast.Name) else self.fresh()
        return name, [assigned(name, value, call)]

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
        end: tuple[str, list[ast.expr]] = ("write", [called(REDIRECT_END, [], call)])
        *before, guarded = self.ended(call, target, inner, "redirect_stdout", end)
        return [*before, begin, guarded]

    def with_redirect_stderr(self, call: ast.Call, target: ast.expr | None, inner: list[ast.stmt]) -> list[ast.stmt]:
        raise error_at(call, Code.UNSUPPORTED_SYNTAX, "`redirect_stderr` is not supported", help_only(STDERR_ADVICE))


def lower_contextlib(tree: ast.Module) -> None:
    if not imports_module(tree, MODULE):
        return
    unfold_imports(tree, MODULE, FORMS)
    forms = Forms()
    forms.visit(tree)
    for node in module_reads(tree, MODULE):
        found = f"contextlib.{node.attr}"
        if node.attr in FORMS:
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, f"`{found}` {ONLY_WITH}")
        raise error_at(node, Code.UNRESOLVED_IMPORT, f"typethon has no `{found}`")
    start = next((i for i, s in enumerate(tree.body) if plain_import(s, MODULE)), 0)
    anchor = tree.body[start] if tree.body else None
    tree.body = [s for s in tree.body if not plain_import(s, MODULE)]
    if forms.kept and anchor is not None:
        names = [placed(ast.alias(n), anchor) for n in sorted(forms.kept)]
        tree.body.insert(start, placed(ast.ImportFrom(MODULE, names, 0), anchor))


class Buffers(ast.NodeTransformer):
    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id in TYPING_BUFFERS and isinstance(node.ctx, ast.Load):
            return part_of(loaded(IO, node), TYPING_BUFFERS[node.id], node)
        return node


def typing_buffers(stmt: ast.stmt) -> list[str]:
    if isinstance(stmt, ast.ImportFrom) and stmt.module == "typing" and stmt.level == 0:
        return [a.name for a in stmt.names if a.name in TYPING_BUFFERS]
    return []


def lower_buffers(tree: ast.Module) -> None:
    unfold_imports(tree, IO, BUFFER_CLASSES)
    found = [s for s in tree.body if typing_buffers(s)]
    if not found:
        return
    body: list[ast.stmt] = []
    for stmt in tree.body:
        if stmt in found:
            assert isinstance(stmt, ast.ImportFrom)
            stmt.names = [a for a in stmt.names if a.name not in TYPING_BUFFERS]
            body.append(placed(ast.Import([ast.alias(IO)]), stmt))
            body += [stmt] if stmt.names else []
        else:
            body.append(stmt)
    tree.body = body
    Buffers().visit(tree)


def lower_context_forms(tree: ast.Module) -> None:
    lower_buffers(tree)
    lower_contextlib(tree)

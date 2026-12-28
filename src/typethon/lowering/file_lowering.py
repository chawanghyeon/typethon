import ast
from collections.abc import Callable, Container, Iterable
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.lowering.unpacking import Reads
from typethon.syntax.astutil import placed
from typethon.syntax.calls import STREAM_CALL, starred
from typethon.syntax.comprehensions import items_written
from typethon.syntax.expressions import dotted_name, is_none, named, string_literal
from typethon.syntax.new_nodes import (
    assigning,
    called,
    called_method,
    deleting,
    joined_text,
    loaded,
    store_name,
    written_to,
)
from typethon.syntax.scopes import global_names
from typethon.syntax.walk import Transformer, copied, own_nodes, walk

STREAMS = {"stdin": 0, "stdout": 1, "stderr": 2, "stdin.buffer": 3, "stdout.buffer": 4, "stderr.buffer": 5}
PRINTED = {**STREAMS, "print": 7}
TO_STDOUT = ("$stdout",)
PRINT_KEYWORDS = ("sep", "end", "file", "flush")
READ_AGAIN = (ast.Name, ast.Attribute, ast.Constant, ast.UnaryOp, ast.BoolOp, ast.Compare)
READ_PARTS = (*READ_AGAIN, ast.expr_context, ast.boolop, ast.cmpop, ast.unaryop)
PRINT_SHAPE = f"`print` takes the keywords {', '.join(f'`{k}`' for k in PRINT_KEYWORDS)}, once each"
LOOPED = "while a loop reads the one it holds"
RENAMED = help_only("give the other file a name of its own")
LITERAL = "`sep` and `end` of `print(..., file=...)` are string literals"


def hidden_stream(name: str) -> str:
    return f"${name.replace('.', '_')}"


def stream_name(e: ast.Attribute) -> str | None:
    path = dotted_name(e)
    name = "" if path is None else path.removeprefix("sys.")
    return name if name != path and name in STREAMS else None


def is_stream(e: ast.AST) -> bool:
    return isinstance(e, ast.Name) and e.id in {hidden_stream(s) for s in STREAMS}


def opens_file(e: ast.expr) -> bool:
    return isinstance(e, ast.Call) and named(e.func, ("open",))


def files_opened(nodes: Iterable[ast.AST]) -> list[ast.Name]:
    assigns = [n for n in nodes if isinstance(n, ast.Assign) and len(n.targets) == 1 and opens_file(n.value)]
    return [n.targets[0] for n in assigns if isinstance(n.targets[0], ast.Name)]


def leaves_loop(block: list[ast.stmt]) -> bool:
    left = bool(block) and isinstance(block[-1], ast.Break | ast.Return)
    return left and not any(isinstance(n, ast.Continue) for s in block for n in walk(s))


def inner_blocks(s: ast.stmt) -> list[list[ast.stmt]]:
    if isinstance(s, ast.If):
        return [s.body, s.orelse]
    if isinstance(s, ast.Try) and all(isinstance(h.body[-1], ast.Break | ast.Return | ast.Raise) for h in s.handlers):
        return [s.body, *(h.body for h in s.handlers), s.orelse, s.finalbody]
    return []


def opened_again(block: list[ast.stmt]) -> list[ast.Name]:
    if leaves_loop(block):
        return []
    found: list[ast.Name] = []
    for s in block:
        inner = inner_blocks(s)
        found += [n for part in inner for n in opened_again(part)] if inner else files_opened([s, *own_nodes(s)])
    return found


def text_literal(e: ast.expr | None, default: str) -> str:
    if e is None:
        return default
    text = string_literal(e)
    if text is None:
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, LITERAL, help_only("write the text where `print` is called"))
    return text


def method_call(receiver: ast.expr, name: str, args: list[ast.expr], at: ast.AST) -> ast.stmt:
    return placed(ast.Expr(called_method(receiver, name, args, at)), at)


def write_call(receiver: ast.expr, text: ast.expr, at: ast.AST) -> ast.stmt:
    return method_call(receiver, "write", [text], at)


def read_after(e: ast.expr, name: str) -> ast.expr:
    if not all(isinstance(n, READ_PARTS) for n in walk(e)):
        raise error_at(
            e,
            Code.UNSUPPORTED_SYNTAX,
            f"`{name}` of `print(..., flush=...)` is read again after the text is written, so it is a variable, a "
            "field or a comparison of them",
            help_only("keep the value in a variable first"),
        )
    return copied(e)


@dataclass(frozen=True)
class Writers:
    reads: Reads
    rebinds: Callable[[ast.expr], bool]
    shown: Container[str]

    def reads_late(self, item: ast.expr, receiver: ast.expr, given: Container[str]) -> bool:
        path = dotted_name(item)
        if path is None or path.partition(".")[0] in given:
            return False
        if self.rebinds(item) or not self.reads.settled(item):
            return False
        return isinstance(item, ast.Name) or self.reads.settled(receiver)

    def makes_shown(self, item: ast.expr) -> bool:
        return isinstance(item, ast.Call) and named(item.func, self.shown)


class FileLowering(Transformer):
    def __init__(
        self, sys_imported: bool, own_writers: Writers | None, fresh: Callable[[], str], changing: set[str]
    ) -> None:
        self.sys_imported = sys_imported
        self.own_writers = own_writers
        self.fresh = fresh
        self.changing = changing
        self.used: list[set[str]] = []
        self.files: list[set[str]] = []

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        self.used.append(set())
        self.files.append({n.id for n in files_opened(own_nodes(node))})
        self.generic_visit(node)
        used = self.used.pop()
        self.files.pop()
        made = [self.stream(node, name) for name in PRINTED if name in used]
        node.body = [*made, *node.body]
        return node

    def stream(self, at: ast.AST, name: str) -> ast.stmt:
        call = placed(
            ast.Call(func=loaded(STREAM_CALL, at), args=[placed(ast.Constant(PRINTED[name]), at)], keywords=[]), at
        )
        return placed(ast.Assign([store_name(hidden_stream(name), at)], call), at)

    def visit_Lambda(self, node: ast.Lambda) -> ast.Lambda:
        self.used.append(set())
        self.generic_visit(node)
        if self.used.pop():
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, "a lambda cannot use a `sys` stream")
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        name = stream_name(node)
        if name is None:
            self.generic_visit(node)
            return node
        if not self.sys_imported:
            raise error_at(node, Code.MISSING_IMPORT, f"`sys.{name}` is used without `import sys`")
        if not isinstance(node.ctx, ast.Load):
            raise error_at(
                node,
                Code.UNRESOLVED_IMPORT,
                f"`sys.{name}` is not supported",
                help_only("`sys` provides `stdin`, `stdout` and `stderr`"),
            )
        self.used[-1].add(name)
        return placed(loaded(hidden_stream(name), node), node)

    def is_file(self, e: ast.expr) -> bool:
        return is_stream(e) or (isinstance(e, ast.Name) and bool(self.files) and e.id in self.files[-1])

    def visit_Expr(self, node: ast.Expr) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        call = node.value
        if isinstance(call, ast.Call) and named(call.func, ("print",)):
            call.keywords = [kw for kw in call.keywords if kw.arg != "file" or not named(kw.value, TO_STDOUT)]
            flushed = self.flushed(call)
            return [*self.printed(node, call), *flushed]
        if isinstance(call, ast.YieldFrom) and self.is_file(call.value):
            return self.yielded_lines(node, call)
        if not isinstance(call, ast.Call):
            return node
        f = call.func
        if isinstance(f, ast.Attribute) and f.attr == "writelines" and self.is_file(f.value):
            return self.lines_written(node, call, f.value)
        return node

    def flushed(self, call: ast.Call) -> list[ast.stmt]:
        given = {kw.arg: kw.value for kw in call.keywords}
        flag = given.get("flush")
        if flag is None:
            return []
        call.keywords = [kw for kw in call.keywords if kw.arg != "flush"]
        if isinstance(flag, ast.Constant) and not flag.value:
            return []
        if "file" in given:
            receiver = read_after(given["file"], "file")
        else:
            self.used[-1].add("print")
            receiver = loaded(hidden_stream("print"), call)
        flush = method_call(receiver, "flush", [], call)
        if isinstance(flag, ast.Constant):
            return [flush]
        return [placed(ast.If(read_after(flag, "flush"), [flush], []), flag)]

    def printed(self, node: ast.Expr, call: ast.Call) -> list[ast.stmt]:
        given = {kw.arg: kw.value for kw in call.keywords}
        if "file" not in given:
            return [node]
        if len(given) != len(call.keywords) or any(k not in PRINT_KEYWORDS for k in given):
            raise error_at(call, Code.INVALID_ARGUMENTS, PRINT_SHAPE)
        if starred(call.args):
            raise error_at(call, Code.UNSUPPORTED_SYNTAX, "`print(..., file=...)` takes its values one by one")
        sep, end = text_literal(given.get("sep"), " "), text_literal(given.get("end"), "\n")
        parts: list[str | ast.expr] = []
        for k, value in enumerate(call.args):
            shown = "None" if is_none(value) else value
            parts += [sep, shown] if k else [shown]
        file = given["file"]
        if self.own_writers is not None and not self.is_file(file) and not opens_file(file):
            return self.written_apart(node, file, [*parts, end], self.own_writers)
        text = joined_text([*parts, end], node)
        return [placed(ast.Expr(written_to(file, text, node)), node)]

    def written_apart(
        self, node: ast.Expr, receiver: ast.expr, parts: list[str | ast.expr], writers: Writers
    ) -> list[ast.stmt]:
        shown: list[ast.stmt] = []
        ended: list[ast.stmt] = []
        texts = [joined_text([part], node) for part in parts]
        given = self.changing | {n.target.id for n in walk(node) if isinstance(n, ast.NamedExpr)}
        for k, part in enumerate(parts):
            if isinstance(part, str | ast.Constant) or writers.reads_late(part, receiver, given):
                continue
            name = f"$p{self.fresh()}"
            kept = loaded(name, node)
            if writers.makes_shown(part):
                shown.append(assigning(name, part, node))
                texts[k] = joined_text([kept], node)
                ended.append(deleting(name, node))
            else:
                shown.append(assigning(name, texts[k], node))
                texts[k] = kept
        return [*shown, *self.each_written(node, receiver, texts, writers.reads), *ended]

    def each_written(self, node: ast.Expr, receiver: ast.expr, texts: list[ast.expr], reads: Reads) -> list[ast.stmt]:
        if isinstance(receiver, ast.IfExp):
            body, other = (self.each_written(node, e, texts, reads) for e in (receiver.body, receiver.orelse))
            return [placed(ast.If(receiver.test, body, other), node)]
        if reads.settled(receiver):
            return [write_call(copied(receiver), copied(text), node) for text in texts]
        name = f"$p{self.fresh()}"
        ended = [deleting(name, node)] if isinstance(receiver, ast.Call) else []
        writes = [write_call(loaded(name, node), copied(text), node) for text in texts]
        return [assigning(name, receiver, node), *writes, *ended]

    def lines_written(self, node: ast.Expr, call: ast.Call, receiver: ast.expr) -> list[ast.stmt]:
        if len(call.args) != 1 or call.keywords:
            raise error_at(call, Code.INVALID_ARGUMENTS, "`writelines` takes one list of lines")
        source = items_written(call.args[0])
        line = f"$l{self.fresh()}"
        body = [write_call(receiver, loaded(line, node), node)]
        entered = method_call(copied(receiver), "$enter", [], node)
        return [entered, placed(ast.For(target=store_name(line, node), iter=source, body=body, orelse=[]), node)]

    def yielded_lines(self, node: ast.Expr, call: ast.YieldFrom) -> ast.stmt:
        line = f"$l{self.fresh()}"
        body: list[ast.stmt] = [placed(ast.Expr(placed(ast.Yield(loaded(line, node)), node)), node)]
        loop = placed(ast.For(target=store_name(line, node), iter=call.value, body=body, orelse=[]), node)
        return self.visit_For(loop)

    def visit_For(self, node: ast.For) -> ast.stmt:
        self.generic_visit(node)
        if not self.is_file(node.iter):
            return node
        if node.orelse or not isinstance(node.target, ast.Name):
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, "a loop over a file takes one name and no `else`")
        for name in opened_again(node.body):
            if named(node.iter, (name.id,)):
                raise error_at(name, Code.BORROW_CONFLICT, f"cannot give `{name.id}` another file {LOOPED}", RENAMED)
        line = f"$l{self.fresh()}"
        method = placed(ast.Attribute(node.iter, "$nextline", ast.Load()), node)
        read = placed(ast.Assign([store_name(line, node)], placed(ast.Call(method, [], []), node)), node)
        size = called("len", [loaded(line, node)], node)
        empty = placed(ast.Compare(size, [ast.Eq()], [placed(ast.Constant(0), node)]), node)
        stop = placed(ast.If(empty, [placed(ast.Break(), node)], []), node)
        take = placed(ast.Assign([node.target], loaded(line, node)), node)
        body = [read, stop, take, *node.body]
        return placed(ast.While(test=placed(ast.Constant(True), node), body=body, orelse=[]), node)


def lower_files(
    func: ast.FunctionDef, sys_imported: bool, own_writers: Writers | None, fresh: Callable[[], str]
) -> None:
    FileLowering(sys_imported, own_writers, fresh, global_names(walk(func), ast.Nonlocal)).visit(func)

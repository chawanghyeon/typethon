import ast
from collections.abc import Callable

from typethon.astutil import loaded, named, placed, starred, string_literal
from typethon.codes import Code
from typethon.errors import error_at, help_only
from typethon.syntax import own_nodes, store_name

STREAMS = {"stdin": 0, "stdout": 1, "stderr": 2}
STREAM_CALL = "$std_stream"
PRINT_KEYWORDS = ("sep", "end", "file")
LITERAL = "`sep` and `end` of `print(..., file=...)` are string literals"


def hidden_stream(name: str) -> str:
    return f"${name}"


def is_stream(e: ast.AST) -> bool:
    return isinstance(e, ast.Name) and e.id in {hidden_stream(s) for s in STREAMS}


def opens_file(e: ast.expr) -> bool:
    return isinstance(e, ast.Call) and named(e.func, ("open",))


def file_names(func: ast.FunctionDef) -> set[str]:
    assigns = [n for n in own_nodes(func) if isinstance(n, ast.Assign) and len(n.targets) == 1]
    return {n.targets[0].id for n in assigns if isinstance(n.targets[0], ast.Name) and opens_file(n.value)}


def text_literal(e: ast.expr | None, default: str) -> str:
    if e is None:
        return default
    text = string_literal(e)
    if text is None:
        raise error_at(e, Code.INVALID_ARGUMENT_TYPE, LITERAL, help_only("write the text where `print` is called"))
    return text


def write_call(receiver: ast.expr, text: ast.expr, at: ast.AST) -> ast.stmt:
    method = placed(ast.Attribute(receiver, "write", ast.Load()), at)
    return placed(ast.Expr(placed(ast.Call(func=method, args=[text], keywords=[]), at)), at)


def joined(parts: list[str | ast.expr], at: ast.AST) -> ast.expr:
    values: list[ast.expr] = []
    for part in parts:
        last = values[-1] if values else None
        if isinstance(part, ast.expr):
            values.append(placed(ast.FormattedValue(part, -1, None), at))
        elif isinstance(last, ast.Constant):
            last.value = f"{last.value}{part}"
        else:
            values.append(placed(ast.Constant(part), at))
    return values[0] if len(values) == 1 and isinstance(values[0], ast.Constant) else placed(ast.JoinedStr(values), at)


class FileLowering(ast.NodeTransformer):
    def __init__(self, sys_imported: bool, fresh: Callable[[], str]) -> None:
        self.sys_imported = sys_imported
        self.fresh = fresh
        self.used: list[set[str]] = []
        self.files: list[set[str]] = []

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        self.used.append(set())
        self.files.append(file_names(node))
        self.generic_visit(node)
        used = self.used.pop()
        self.files.pop()
        made = [self.stream(node, name) for name in STREAMS if name in used]
        node.body = [*made, *node.body]
        return node

    def stream(self, at: ast.AST, name: str) -> ast.stmt:
        call = placed(
            ast.Call(func=loaded(STREAM_CALL, at), args=[placed(ast.Constant(STREAMS[name]), at)], keywords=[]), at
        )
        return placed(ast.Assign([store_name(hidden_stream(name), at)], call), at)

    def visit_Lambda(self, node: ast.Lambda) -> ast.Lambda:
        self.used.append(set())
        self.generic_visit(node)
        if self.used.pop():
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, "a lambda cannot use a `sys` stream")
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if not named(node.value, ("sys",)):
            self.generic_visit(node)
            return node
        if not self.sys_imported:
            raise error_at(node, Code.MISSING_IMPORT, f"`sys.{node.attr}` is used without `import sys`")
        if node.attr not in STREAMS or not isinstance(node.ctx, ast.Load):
            raise error_at(
                node,
                Code.UNRESOLVED_IMPORT,
                f"`sys.{node.attr}` is not supported",
                help_only("`sys` provides `stdin`, `stdout` and `stderr`"),
            )
        self.used[-1].add(node.attr)
        return placed(loaded(hidden_stream(node.attr), node), node)

    def is_file(self, e: ast.expr) -> bool:
        return is_stream(e) or (isinstance(e, ast.Name) and bool(self.files) and e.id in self.files[-1])

    def visit_Expr(self, node: ast.Expr) -> ast.stmt:
        self.generic_visit(node)
        call = node.value
        if not isinstance(call, ast.Call):
            return node
        if named(call.func, ("print",)) and any(kw.arg == "file" for kw in call.keywords):
            return self.printed(node, call)
        f = call.func
        if isinstance(f, ast.Attribute) and f.attr == "writelines" and self.is_file(f.value):
            return self.lines_written(node, call, f.value)
        return node

    def printed(self, node: ast.Expr, call: ast.Call) -> ast.stmt:
        given = {kw.arg: kw.value for kw in call.keywords}
        if len(given) != len(call.keywords) or any(k not in PRINT_KEYWORDS for k in given):
            raise error_at(call, Code.INVALID_ARGUMENTS, "`print` takes the `sep`, `end` and `file` keywords once each")
        if starred(call.args):
            raise error_at(call, Code.UNSUPPORTED_SYNTAX, "`print(..., file=...)` takes its values one by one")
        sep, end = text_literal(given.get("sep"), " "), text_literal(given.get("end"), "\n")
        parts: list[str | ast.expr] = []
        for k, value in enumerate(call.args):
            parts += [sep, value] if k else [value]
        text = joined([*parts, end], node)
        return write_call(given["file"], text, node)

    def lines_written(self, node: ast.Expr, call: ast.Call, receiver: ast.expr) -> ast.stmt:
        if len(call.args) != 1 or call.keywords:
            raise error_at(call, Code.INVALID_ARGUMENTS, "`writelines` takes one list of lines")
        source = call.args[0]
        if isinstance(source, ast.GeneratorExp):
            source = placed(ast.ListComp(source.elt, source.generators), source)
        line = f"$l{self.fresh()}"
        body = [write_call(receiver, loaded(line, node), node)]
        return placed(ast.For(target=store_name(line, node), iter=source, body=body, orelse=[]), node)

    def visit_For(self, node: ast.For) -> ast.stmt:
        self.generic_visit(node)
        if not self.is_file(node.iter):
            return node
        if node.orelse or not isinstance(node.target, ast.Name):
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, "a loop over a file takes one name and no `else`")
        line = f"$l{self.fresh()}"
        method = placed(ast.Attribute(node.iter, "readline", ast.Load()), node)
        read = placed(ast.Assign([store_name(line, node)], placed(ast.Call(method, [], []), node)), node)
        size = placed(ast.Call(loaded("len", node), [loaded(line, node)], []), node)
        empty = placed(ast.Compare(size, [ast.Eq()], [placed(ast.Constant(0), node)]), node)
        stop = placed(ast.If(empty, [placed(ast.Break(), node)], []), node)
        take = placed(ast.Assign([node.target], loaded(line, node)), node)
        body = [read, stop, take, *node.body]
        return placed(ast.While(test=placed(ast.Constant(True), node), body=body, orelse=[]), node)


def lower_files(func: ast.FunctionDef, sys_imported: bool, fresh: Callable[[], str]) -> None:
    FileLowering(sys_imported, fresh).visit(func)

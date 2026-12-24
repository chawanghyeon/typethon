import ast
from collections.abc import Iterable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at
from typethon.middle.library import Lowering, member_call
from typethon.syntax.astutil import placed
from typethon.syntax.calls import starred
from typethon.syntax.expressions import named, string_literal
from typethon.syntax.import_forms import member_path, module_named
from typethon.syntax.statements import assigned_target
from typethon.syntax.walk import Transformer, walk

GET_LOGGER = "logging.getLogger"
LOG_LEVELS = {"debug": 10, "info": 20, "warning": 30, "error": 40, "critical": 50, "exception": 40}
LOG_CALLS = (*LOG_LEVELS, "log", "setLevel", "isEnabledFor")
ROOT_CALLS = (*LOG_LEVELS, "log")
LOGGER_CALLS = ("setLevel", "isEnabledFor")
TRACEBACK = "a traceback is written to stderr only, and this program logs to stdout, where CPython would print it too"
STREAM = "`stream` is `sys.stdout` or `sys.stderr`"


def logger_name(call: ast.Call, executable: bool) -> str:
    if call.keywords or len(call.args) > 1:
        raise error_at(call, Code.INVALID_ARGUMENTS, "`logging.getLogger` takes a name written out, or `__name__`")
    if not call.args:
        return "root"
    name = call.args[0]
    text = string_literal(name)
    if text is not None:
        return text or "root"
    if isinstance(name, ast.Name) and name.id == "__name__" and executable:
        return "__main__"
    raise error_at(name, Code.INVALID_ARGUMENT_TYPE, "a logger is named by a text written out, or by `__name__`")


def logs_to_stdout(funcs: Iterable[ast.FunctionDef]) -> bool:
    calls = [
        n for f in funcs for n in walk(f) if isinstance(n, ast.Call) and member_path(n.func) == "logging.basicConfig"
    ]
    return any(kw.arg == "stream" and member_path(kw.value) == "sys.stdout" for c in calls for kw in c.keywords)


class Loggers(Transformer):
    def __init__(self, given: Lowering) -> None:
        self.given = given
        self.streaming = logs_to_stdout(given.functions)
        self.held: dict[str, str] = {}

    def lower(self, func: ast.FunctionDef, shadowed: set[str]) -> None:
        self.held = {name: text for name, text in self.given.handles.items() if name not in shadowed}
        self.visit(func)

    def logger_made(self, e: ast.expr) -> str | None:
        made = isinstance(e, ast.Call) and member_path(e.func) == GET_LOGGER
        return logger_name(e, self.given.executable) if isinstance(e, ast.Call) and made else None

    def visit_Assign(self, node: ast.Assign) -> ast.stmt:
        target, name = assigned_target(node), self.logger_made(node.value)
        if isinstance(target, ast.Name) and name is not None:
            self.held[target.id] = name
            return placed(ast.Pass(), node)
        self.generic_visit(node)
        return node

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if node.id in self.held:
            message = f"`{node.id}` is a logger, which is used through its methods, as `{node.id}.info(...)`"
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, message)
        return node

    def logger_target(self, f: ast.Attribute) -> tuple[str, bool] | None:
        owner = f.value
        if isinstance(owner, ast.Name) and owner.id in self.held:
            return self.held[owner.id], False
        made = self.logger_made(owner)
        if made is not None:
            return made, False
        if named(owner, ("logging",)) and f.attr in ROOT_CALLS:
            return "root", True
        return None

    def visit_Call(self, node: ast.Call) -> ast.expr:
        f = node.func
        found = self.logger_target(f) if isinstance(f, ast.Attribute) else None
        if found is not None:
            assert isinstance(f, ast.Attribute)
            return self.logger_call(node, f.attr, *found)
        self.generic_visit(node)
        return self.basic_config(node) if member_path(node.func) == "logging.basicConfig" else node

    def basic_config(self, node: ast.Call) -> ast.Call:
        kept: list[ast.keyword] = []
        for kw in node.keywords:
            target = member_path(kw.value)
            if kw.arg != "stream":
                kept.append(kw)
            elif target not in ("sys.stdout", "sys.stderr") or "sys" not in self.given.imported:
                raise error_at(kw.value, Code.INVALID_ARGUMENT_TYPE, STREAM)
            elif target == "sys.stdout":
                kept.append(placed(ast.keyword("$stdout", placed(ast.Constant(True), kw)), kw))
        node.keywords = kept
        return node

    def logger_call(self, node: ast.Call, attr: str, name: str, root: bool) -> ast.expr:
        if attr not in LOG_CALLS:
            raise error_at(node.func, Code.UNRESOLVED_ATTRIBUTE, f"`{attr}` is not supported on a logger in typethon")
        if starred(node.args):
            raise error_at(node, Code.INVALID_ARGUMENTS, "a logger call takes its arguments written out")
        self.check_keywords(node, attr)
        args = [self.visit(a) for a in node.args]
        text, hidden = placed(ast.Constant(name), node), module_named("logging", node)
        if attr in LOGGER_CALLS:
            if len(args) != 1:
                raise error_at(node, Code.INVALID_ARGUMENTS, f"`{attr}` takes one level")
            return member_call(hidden, "$level" if attr == "setLevel" else "$enabled", [text, args[0]], node)
        level, message = self.level_and_message(node, attr, args)
        return member_call(hidden, "$log", [text, level, message, placed(ast.Constant(root), node)], node)

    def check_keywords(self, node: ast.Call, attr: str) -> None:
        traced = attr == "exception"
        for kw in node.keywords:
            if kw.arg != "exc_info" or not isinstance(kw.value, ast.Constant) or type(kw.value.value) is not bool:
                raise error_at(kw.value, Code.INVALID_ARGUMENTS, f"`{attr}` takes no keyword but `exc_info=True`")
            traced = traced or kw.value.value
        if traced and self.streaming:
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, TRACEBACK)

    def level_and_message(self, node: ast.Call, attr: str, args: list[ast.expr]) -> tuple[ast.expr, ast.expr]:
        if attr == "log" and len(args) > 1:
            level, *rest = args
        else:
            level, rest = placed(ast.Constant(LOG_LEVELS.get(attr, 0)), node), args
        if not rest or (attr == "log" and len(args) < 2):
            raise error_at(node, Code.INVALID_ARGUMENTS, f"`{attr}` takes a message")
        message, *values = rest
        if not values:
            return level, message
        if string_literal(message) is None:
            raise error_at(message, Code.INVALID_FORMAT, "a log message with arguments is a text written out")
        formatted = ast.BinOp(message, ast.Mod(), placed(ast.Tuple(values, ast.Load()), node))
        return level, placed(formatted, node)

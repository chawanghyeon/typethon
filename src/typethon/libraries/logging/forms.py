import ast
import re
import string

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, error_at, help_only, top_of
from typethon.libraries.logging.loggers import LOG_LEVELS
from typethon.middle.library import Expansion
from typethon.syntax.astutil import placed
from typethon.syntax.calls import calls_builtin, keyword_values
from typethon.syntax.expressions import dotted_name, is_none, listed_items, named, string_literal
from typethon.syntax.import_forms import (
    imports_module,
    member_path,
    module_named,
    reads_member,
    reads_module,
    unfold_imports,
    whole_imports,
)
from typethon.syntax.imports import imports_in
from typethon.syntax.new_nodes import called_method, constants_at, part_of
from typethon.syntax.statements import assigned_targets
from typethon.syntax.walk import Transformer, walk

MODULE, HANDLERS, ROTATING = "logging", "logging.handlers", "RotatingFileHandler"
GET_LOGGER, CONFIG, FORMATTER = "getLogger", "basicConfig", "Formatter"
MADE = {
    "StreamHandler": "$on_stream",
    "FileHandler": "$on_file",
    "NullHandler": "$on_nothing",
    f"handlers__{ROTATING}": "$on_rotating",
}
ROOT_CALLS = (*LOG_LEVELS, "log")
NAMES = (*MADE, *ROOT_CALLS, GET_LOGGER, CONFIG, FORMATTER, "Handler", "Logger", "LogRecord")
STREAMS = {"sys.stdout": 1, "sys.stderr": 2}
FILED = ("FileHandler", f"handlers__{ROTATING}")
TRACEBACK = "a traceback is written to stderr only, and this program logs to stdout, where CPython would print it too"
TRACED_FILE = "a traceback is written to stderr only, and this program logs to a file, where CPython would write it too"
STREAM = "`stream` is `sys.stdout` or `sys.stderr`"
NAMED = "a logger is named by a text written out, or by `__name__`"
CONSTRUCTED = {
    "Logger": ("a logger is made by `logging.getLogger`", "write `logging.getLogger(name)`"),
    "Handler": ("`logging.Handler` writes nowhere", "write `logging.StreamHandler()` or `logging.FileHandler(path)`"),
    "LogRecord": ("a log record is made by a logger call", "call a method of the logger, as `logger.info(...)`"),
}
SUBCLASSED = "loggers share a handler, so no class of the program can be one: its own fields would have several owners"
SUBCLASS_ADVICE = "write a subclass of `logging.Formatter`, whose `format` receives each record"
TESTED = "typethon has one handler type, so beside a handler class `isinstance` names only handler classes of `logging`"
TEST_ADVICE = "test the other classes in an `isinstance` of their own"
BY_SIZE = f"a file is rotated by its size: write `{ROTATING}(path, maxBytes=1000000, backupCount=7)`"
METHOD_BY_NAME = "a method is known when the program is compiled, so a logger's level is a number, not a method name"
LEVEL_BY_NAME = "write `logger.log(logging.getLevelNamesMapping()[level.upper()], message)`"
FIELD = re.compile(r"%(?:%|\((?P<name>\w+)\)[#0 +-]*\d*(?:\.\d+)?(?P<kind>\w))")
NUMBERS = "srdiueEfFgG"
FIELDS = {
    **dict.fromkeys(("asctime", "levelname", "message", "name", "processName", "threadName"), "sr"),
    **dict.fromkeys(("levelno", "process"), f"{NUMBERS}xXo"),
    **dict.fromkeys(("created", "msecs"), NUMBERS),
}


def not_provided(errors: Diagnostics, node: ast.AST, name: str) -> None:
    advice = BY_SIZE if name == "TimedRotatingFileHandler" else f"`{HANDLERS}` provides `{ROTATING}`"
    errors.unresolved(node, f"typethon has no `{HANDLERS}.{name}`", help_only(advice))


def lower_handlers(tree: ast.Module, given: Expansion) -> None:
    whole_imports(tree, (MODULE,), (HANDLERS,))
    if not imports_module(tree, HANDLERS):
        return
    unfold_imports(tree, HANDLERS, (), given.errors)
    for i in [i for i in imports_in(tree) if i.absolute and i.module == HANDLERS]:
        if isinstance(i.statement, ast.Import):
            i.alias.name = MODULE
        elif i.name == ROTATING:
            i.statement.module = MODULE
            i.alias.name, i.alias.asname = f"handlers__{ROTATING}", i.path
        else:
            not_provided(given.errors, i.statement, i.name)
    HandlerNames(given.errors).visit(tree)
    given.errors.settle(tree)


class HandlerNames(Transformer):
    def __init__(self, errors: Diagnostics) -> None:
        self.errors = errors

    def visit_Attribute(self, node: ast.Attribute) -> ast.Attribute:
        self.generic_visit(node)
        owner = node.value
        if not isinstance(owner, ast.Attribute) or not reads_member(owner, MODULE, "handlers"):
            return node
        if node.attr != ROTATING:
            not_provided(self.errors, node, node.attr)
        node.value, node.attr = owner.value, f"handlers__{ROTATING}"
        return node


def member(func: ast.expr) -> str:
    return next((name for name in NAMES if reads_member(func, MODULE, name)), "")


def stream_given(node: ast.Call) -> ast.expr | None:
    first = node.args[0] if node.args and member(node.func) == "StreamHandler" else None
    return keyword_values(node).get("stream", first)


def outputs(tree: ast.Module) -> tuple[bool, bool]:
    to_stdout, to_file = False, False
    for node in walk(tree):
        name = member(node.func) if isinstance(node, ast.Call) else ""
        if isinstance(node, ast.Call) and name in (CONFIG, "StreamHandler"):
            stream = stream_given(node)
            to_stdout = to_stdout or (stream is not None and member_path(stream) == "sys.stdout")
            to_file = to_file or "filename" in keyword_values(node)
        to_file = to_file or name in FILED
    return to_stdout, to_file


def logger_names(s: ast.AST) -> list[str]:
    if not isinstance(s, ast.Assign | ast.AnnAssign):
        return []
    made = isinstance(s.value, ast.Call) and member(s.value.func) == GET_LOGGER
    return [dotted_name(t) or "" for t in assigned_targets(s)] if made else []


def format_error(text: str) -> str | None:
    if "%" in FIELD.sub("", text):
        return "a log format holds only `%(name)s` fields and `%%`"
    for m in FIELD.finditer(text):
        if m["name"] and m["kind"] not in FIELDS.get(m["name"], ""):
            return f"`%({m['name']}){m['kind']}` is not a field of a log record typethon supports"
    return None


def names_in(text: str, style: str) -> list[str]:
    if style == "$":
        return [m["named"] or m["braced"] for m in string.Template.pattern.finditer(text) if m["named"] or m["braced"]]
    try:
        return [name for _, name, _, _ in string.Formatter().parse(text) if name]
    except ValueError:
        return []


def style_error(text: str, style: str) -> str | None:
    if style == "%":
        return format_error(text)
    unknown = [name for name in names_in(text, style) if name.isidentifier() and name not in FIELDS]
    return f"`{unknown[0]}` is not a field of a log record typethon supports" if unknown else None


class LoggingForms(Transformer):
    def __init__(self, tree: ast.Module, given: Expansion) -> None:
        self.errors = given.errors
        self.executable = given.executable
        self.imported = given.libraries.imported(tree)
        self.to_stdout, self.to_file = outputs(tree)
        self.own = {n.name for n in walk(tree) if isinstance(n, ast.FunctionDef | ast.AsyncFunctionDef)}
        self.loggers = {name for n in walk(tree) for name in logger_names(n)}

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        for base in node.bases:
            if member(base) in (*MADE, "Handler"):
                self.errors.unsupported(base, SUBCLASSED, SUBCLASS_ADVICE)
        self.generic_visit(node)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        return part_of(module_named(MODULE, node), "Handler", node) if member(node) in MADE else node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        name = member(node.func)
        self.check_traceback(node)
        self.check_method(node.func)
        if calls_builtin(node, "isinstance") and len(node.args) == 2:
            self.ask_kind(node)
        if calls_builtin(node, "getattr") and len(node.args) in (2, 3) and reads_module(node.args[0], MODULE):
            self.read_level(node)
        if name in CONSTRUCTED:
            self.errors.unsupported(node, *CONSTRUCTED[name])
        if name in ("StreamHandler", CONFIG):
            self.numbered(node)
        if name in (CONFIG, FORMATTER):
            self.check_format(node)
        if name == GET_LOGGER and node.args:
            node.args[0] = self.module_name(node.args[0])
        if name in MADE:
            node.func = self.on_handler(MADE[name], node)
        elif name in ROOT_CALLS:
            root = called_method(part_of(module_named(MODULE, node), "Logger", node), "$prepared", [], node)
            node.func = part_of(root, name, node.func)
        self.generic_visit(node)
        return node

    def read_level(self, node: ast.Call) -> None:
        _, *rest = node.args
        optional = len(rest) == 2 and is_none(rest[1])
        reader = "$level_named" if len(rest) == 1 else "$level_if_known" if optional else "$level_or"
        node.func = self.on_handler(reader, node)
        node.args = rest[:1] if optional else rest

    def check_method(self, func: ast.expr) -> None:
        if not isinstance(func, ast.Call) or not calls_builtin(func, "getattr") or len(func.args) != 2:
            return
        if dotted_name(func.args[0]) in self.loggers and string_literal(func.args[1]) is None:
            self.errors.unsupported(func, METHOD_BY_NAME, LEVEL_BY_NAME)

    def on_handler(self, name: str, node: ast.Call) -> ast.Attribute:
        return part_of(part_of(module_named(MODULE, node), "Handler", node), name, node)

    def ask_kind(self, node: ast.Call) -> None:
        handler, kinds = node.args
        if not any(isinstance(n, ast.Attribute) and member(n) in MADE for n in walk(kinds)):
            return
        names = [member(kind) for kind in listed_items(kinds)]
        if not {*names} <= {*MADE, "Handler"}:
            self.errors.unsupported(kinds, TESTED, TEST_ADVICE)
            return
        asked = " ".join(name.removeprefix("handlers__") for name in names)
        node.func, node.args = self.on_handler("$one_of", node), [handler, *constants_at([asked], kinds)]

    def check_traceback(self, node: ast.Call) -> None:
        if not isinstance(node.func, ast.Attribute) or node.func.attr not in ROOT_CALLS or node.func.attr in self.own:
            return
        asked = keyword_values(node).get("exc_info")
        silent = isinstance(asked, ast.Constant) and not asked.value
        traced = bool(node.args) and node.func.attr == "exception" and not silent
        traced = traced or (asked is not None and not silent)
        if traced and (self.to_stdout or self.to_file):
            with self.errors.within():
                raise error_at(node, Code.UNSUPPORTED_SYNTAX, TRACEBACK if self.to_stdout else TRACED_FILE)

    def numbered(self, node: ast.Call) -> None:
        stream = stream_given(node)
        if stream is None:
            node.args += constants_at([2], node) if member(node.func) == "StreamHandler" else []
            return
        number = 2 if is_none(stream) else STREAMS.get(member_path(stream))
        if number is None:
            with self.errors.within():
                raise error_at(stream, Code.INVALID_ARGUMENT_TYPE, STREAM)
        (made,) = constants_at([number or 2], stream)
        node.args = [made if arg is stream else arg for arg in node.args]
        for kw in node.keywords:
            kw.value = made if kw.value is stream else kw.value

    def check_format(self, node: ast.Call) -> None:
        given = keyword_values(node)
        positional = dict(zip(("fmt", "datefmt", "style"), node.args, strict=False))
        written = given.get("format", given.get("fmt", positional.get("fmt")))
        style = given.get("style", positional.get("style"))
        text = None if written is None else string_literal(written)
        known = "%" if style is None else string_literal(style)
        wrong = style_error(text, known) if text and known else None
        if wrong is not None and written is not None:
            with self.errors.within():
                raise error_at(written, Code.INVALID_FORMAT, wrong)

    def module_name(self, name: ast.expr) -> ast.expr:
        if not named(name, ("__name__",)):
            return name
        if not self.executable:
            with self.errors.within():
                raise error_at(name, Code.INVALID_ARGUMENT_TYPE, NAMED)
        module = top_of(self.errors.tops, vars(name).get("file")).module
        return placed(ast.Constant("main" if self.imported and module == "__main__" else module), name)


def lower_logging(tree: ast.Module, given: Expansion) -> None:
    if not imports_module(tree, MODULE):
        return
    unfold_imports(tree, MODULE, NAMES, given.errors)
    LoggingForms(tree, given).visit(tree)
    given.errors.settle(tree)

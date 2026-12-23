import ast
import copy
from collections.abc import Iterable
from dataclasses import dataclass, field

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import error_at, help_only
from typethon.middle.program import Twins
from typethon.middle.system import CONSTANTS, LOG_CALLS, LOG_LEVELS, dotted, logger_name
from typethon.syntax.astutil import (
    assigned_target,
    called,
    indexed,
    loaded,
    membership,
    placed,
    starred,
    string_literal,
)

MUTATORS = ("append", "extend", "insert", "remove", "pop", "clear", "sort", "reverse")
ROOT_CALLS = (*LOG_LEVELS, "log")
LOGGER_CALLS = ("setLevel", "isEnabledFor")
ARGV_COPY = "`sys.argv` is a copy in typethon, so changing it changes nothing"
ARGV_HELP = "copy it into a list of your own first: `args = list(sys.argv)`"
ENVIRON_READ_ONLY = "`os.environ` is read only in typethon, as a program gives its children no environment to change"
TRACEBACK = "a traceback is written to stderr only, and this program logs to stdout, where CPython would print it too"
STREAM = "`stream` is `sys.stdout` or `sys.stderr`"


def pure_path(e: ast.expr) -> bool:
    if isinstance(e, ast.Name) or string_literal(e) is not None:
        return True
    if isinstance(e, ast.Attribute):
        return pure_path(e.value)
    return isinstance(e, ast.Subscript) and isinstance(e.slice, ast.Constant) and pure_path(e.value)


def repeatable(e: ast.expr) -> bool:
    return pure_path(e) or (isinstance(e, ast.List) and all(isinstance(item, ast.Constant) for item in e.elts))


def bound_arguments(node: ast.Call, names: tuple[str, ...], limit: int) -> dict[str, ast.expr] | None:
    if len(node.args) > limit or starred(node.args):
        return None
    found = dict(zip(names, node.args, strict=False))
    for kw in node.keywords:
        if kw.arg not in names or kw.arg in found:
            return None
        found[kw.arg] = kw.value
    return found


def store_of(name: str, at: ast.AST) -> ast.Name:
    return placed(ast.Name(name, ast.Store()), at)


def random_call(name: str, args: list[ast.expr], node: ast.AST) -> ast.Call:
    return call_of(loaded("random", node), name, args, node)


def length_of(seq: ast.expr, node: ast.AST) -> ast.Call:
    return placed(ast.Call(loaded("len", node), [copy.deepcopy(seq)], []), node)


def each_of(source: ast.expr, name: str, node: ast.AST) -> ast.comprehension:
    return ast.comprehension(store_of(name, node), source, [], 0)


def pick_choice(node: ast.Call, twins: Twins) -> ast.expr | None:
    found = bound_arguments(node, ("seq",), 1)
    if found is None or "seq" not in found or not pure_path(found["seq"]):
        return None
    counted = length_of(found["seq"], node)
    picked = indexed(found["seq"], random_call("$choose", [counted], node), node)
    twins[picked] = [(picked.value, *counted.args)]
    return picked


def pick_sample(node: ast.Call, twins: Twins) -> ast.expr | None:
    found = bound_arguments(node, ("population", "k"), 2)
    if found is None or len(found) != 2 or not pure_path(found["population"]):
        return None
    seq = found["population"]
    counted, item = length_of(seq, node), indexed(seq, loaded("$pick", node), node)
    span = called("range", [counted], node)
    positions = placed(ast.ListComp(loaded("$position", node), [each_of(span, "$position", node)]), node)
    drawn = random_call("sample", [positions, found["k"]], node)
    picked = placed(ast.ListComp(item, [each_of(drawn, "$pick", node)]), node)
    twins[picked] = [(item.value, *counted.args)]
    return picked


def pick_choices(node: ast.Call, twins: Twins) -> ast.expr | None:
    found = bound_arguments(node, ("population", "weights", "k"), 2)
    if found is None or "population" not in found or not pure_path(found["population"]):
        return None
    seq, weights = found["population"], found.get("weights")
    if isinstance(weights, ast.Constant) and weights.value is None:
        weights = None
    if weights is not None and not repeatable(weights):
        return None
    counted, weighed = length_of(seq, node), copy.deepcopy(weights)
    if weighed is None:
        scaled = ast.BinOp(random_call("random", [], node), ast.Mult(), counted)
        index: ast.expr = placed(ast.Call(loaded("int", node), [placed(scaled, node)], []), node)
    else:
        index = random_call("$weighted", [weighed, counted], node)
    count = found.get("k", placed(ast.Constant(1), node))
    span = called("range", [count], node)
    item = indexed(seq, index, node)
    picked = placed(ast.ListComp(item, [each_of(span, "$draw", node)]), node)
    twins[picked] = [(item.value, *counted.args), *([] if weighed is None else [(weighed,)])]
    return picked


PICKS = {"random.choice": pick_choice, "random.sample": pick_sample, "random.choices": pick_choices}


@dataclass(frozen=True)
class SystemScope:
    imported: set[str] = field(default_factory=set)
    loggers: dict[str, str] = field(default_factory=dict)
    executable: bool = True
    streaming: bool = False


def logs_to_stdout(funcs: Iterable[ast.FunctionDef]) -> bool:
    calls = [
        n for f in funcs for n in ast.walk(f) if isinstance(n, ast.Call) and dotted(n.func) == "logging.basicConfig"
    ]
    return any(kw.arg == "stream" and dotted(kw.value) == "sys.stdout" for c in calls for kw in c.keywords)


def call_of(target: ast.expr, name: str, args: list[ast.expr], node: ast.AST) -> ast.Call:
    func = placed(ast.Attribute(copy.deepcopy(target), name, ast.Load()), node)
    return placed(ast.Call(func, args, []), node)


class SystemRewriter(ast.NodeTransformer):
    def __init__(self, scope: SystemScope, shadowed: set[str], twins: Twins) -> None:
        self.scope = scope
        self.twins = twins
        self.held = {name: text for name, text in scope.loggers.items() if name not in shadowed}

    def active(self, e: ast.expr, path: str) -> bool:
        return dotted(e) == path and path.partition(".")[0] in self.scope.imported

    def logger_made(self, e: ast.expr) -> str | None:
        made = isinstance(e, ast.Call) and self.active(e.func, "logging.getLogger")
        return logger_name(e, self.scope.executable) if isinstance(e, ast.Call) and made else None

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

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        path = dotted(node)
        if path is None or path.partition(".")[0] not in self.scope.imported or not isinstance(node.ctx, ast.Load):
            return node
        if path in CONSTANTS:
            return placed(ast.Constant(CONSTANTS[path]), node)
        return call_of(node.value, "$argv", [], node) if path == "sys.argv" else node

    def logger_target(self, f: ast.Attribute) -> tuple[str, bool] | None:
        owner = f.value
        if isinstance(owner, ast.Name) and owner.id in self.held:
            return self.held[owner.id], False
        made = self.logger_made(owner)
        if made is not None:
            return made, False
        if self.active(owner, "logging") and f.attr in ROOT_CALLS:
            return "root", True
        return None

    def visit_Call(self, node: ast.Call) -> ast.expr:
        f = node.func
        if isinstance(f, ast.Attribute) and f.attr in MUTATORS and self.active(f.value, "sys.argv"):
            raise error_at(f, Code.UNSUPPORTED_SYNTAX, ARGV_COPY, help_only(ARGV_HELP))
        found = self.logger_target(f) if isinstance(f, ast.Attribute) else None
        if found is not None:
            assert isinstance(f, ast.Attribute)
            return self.logger_call(node, f.attr, *found)
        self.generic_visit(node)
        pick = PICKS.get(dotted(node.func) or "")
        picked = pick(node, self.twins) if pick is not None and "random" in self.scope.imported else None
        if picked is not None:
            return picked
        if self.active(node.func, "logging.basicConfig"):
            return self.basic_config(node)
        if isinstance(node.func, ast.Attribute) and self.active(node.func, "os.environ.get"):
            node.func.attr = "$get"
        if not (self.active(node.func, "os.path.join") and len(node.args) > 2 and not node.keywords):
            return node
        joined = node.args[0]
        for part in node.args[1:]:
            joined = placed(ast.Call(copy.deepcopy(node.func), [joined, part], []), node)
        return joined

    def basic_config(self, node: ast.Call) -> ast.Call:
        kept: list[ast.keyword] = []
        for kw in node.keywords:
            target = dotted(kw.value)
            if kw.arg != "stream":
                kept.append(kw)
            elif target not in ("sys.stdout", "sys.stderr") or "sys" not in self.scope.imported:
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
        text, hidden = placed(ast.Constant(name), node), loaded("logging", node)
        if attr in LOGGER_CALLS:
            if len(args) != 1:
                raise error_at(node, Code.INVALID_ARGUMENTS, f"`{attr}` takes one level")
            return call_of(hidden, "$level" if attr == "setLevel" else "$enabled", [text, args[0]], node)
        level, message = self.level_and_message(node, attr, args)
        return call_of(hidden, "$log", [text, level, message, placed(ast.Constant(root), node)], node)

    def check_keywords(self, node: ast.Call, attr: str) -> None:
        traced = attr == "exception"
        for kw in node.keywords:
            if kw.arg != "exc_info" or not isinstance(kw.value, ast.Constant) or type(kw.value.value) is not bool:
                raise error_at(kw.value, Code.INVALID_ARGUMENTS, f"`{attr}` takes no keyword but `exc_info=True`")
            traced = traced or kw.value.value
        if traced and self.scope.streaming:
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

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        loaded_value = isinstance(node.ctx, ast.Load)
        if not loaded_value and self.active(node.value, "sys.argv"):
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, ARGV_COPY, help_only(ARGV_HELP))
        self.generic_visit(node)
        if not self.active(node.value, "os.environ"):
            return node
        if not loaded_value:
            raise error_at(node, Code.UNSUPPORTED_SYNTAX, ENVIRON_READ_ONLY)
        return call_of(node.value, "$item", [node.slice], node)

    def visit_Compare(self, node: ast.Compare) -> ast.expr:
        self.generic_visit(node)
        op = node.ops[0]
        if len(node.ops) != 1 or not isinstance(op, ast.In | ast.NotIn):
            return node
        if not self.active(node.comparators[0], "os.environ"):
            return node
        has = call_of(node.comparators[0], "$has", [node.left], node)
        return membership(op, has, node)

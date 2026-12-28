import ast

from typethon.diagnostics.errors import Diagnostics, top_of
from typethon.libraries.warnings.callers import CALLER, UNCLEAR, UNCLEAR_ADVICE, Callers, find_callers, take_caller
from typethon.middle.library import Expansion, Forms
from typethon.syntax.arguments import given_arguments
from typethon.syntax.astutil import placed
from typethon.syntax.calls import calls_builtin
from typethon.syntax.expressions import dotted_name, int_literal, is_none, named, string_literal
from typethon.syntax.import_forms import imports_module, module_named, reads_member, unfold_imports
from typethon.syntax.new_nodes import (
    called,
    called_method,
    conjunction,
    constants_at,
    is_present,
    lambda_of,
    loaded,
    module_import,
    part_of,
)
from typethon.syntax.walk import Transformer

MODULE = "warnings"
WARN, SIMPLE, FILTER, CATCH = "warn", "simplefilter", "filterwarnings", "catch_warnings"
WARN_TEXT = f"{WARN}__text"
NAMES = (WARN, SIMPLE, FILTER, CATCH, "resetwarnings", "WarningMessage")
ROOT = "Warning"
BUILTIN = {f"{kind}{ROOT}" for kind in ("User", "Deprecation", "PendingDeprecation", "Runtime", "Syntax", "Future")}
BUILTIN |= {f"{kind}{ROOT}" for kind in ("Import", "Unicode", "Bytes", "Resource", "Encoding")}
ERROR, NAME = "warning", "module_name"
CATEGORY = "a warning category is written out: `UserWarning`, another warning class of Python or a subclass of one"
CATEGORY_ADVICE = "name the class in the call, or write one call for each class"
LEVEL = "`stacklevel` is 1 or 2, written out"
LEVEL_ADVICE = "leave it out for the line of the call, or write 2 for the line that called the function"
SOURCE = "`warnings.warn` takes a message, a category and a `stacklevel`"
SOURCE_ADVICE = "leave `source` out"
PATTERN = "`message` and `module` of `warnings.filterwarnings` are texts written out"
PATTERN_ADVICE = "write the regular expression in the call"
ENTERED = "`warnings.catch_warnings` stands in a `with` statement, with `record` written as `True` or `False`"
ENTERED_ADVICE = "write `with warnings.catch_warnings(record=True) as caught:`"
OUTSIDE = (
    "Python keeps the warning filters of a program, and an extension module does not reach them",
    "warn in the Python code that calls the module",
)
WARN_PARAMS = ("message", "category", "stacklevel", "source")
FILTER_PARAMS = ("action", "message", "category", "module", "lineno", "append")
SIMPLE_PARAMS = ("action", "category", "lineno", "append")
CATCH_PARAMS = ("record", "module", *SIMPLE_PARAMS)


def warning_classes(tree: ast.Module) -> set[str]:
    found = {ROOT, *BUILTIN}
    for stmt in tree.body:
        if isinstance(stmt, ast.ClassDef) and any(dotted_name(b) in found for b in stmt.bases):
            found.add(stmt.name)
    return found


def asks_caller(node: ast.AST) -> bool:
    if not isinstance(node, ast.Call) or not reads_member(node.func, MODULE, WARN):
        return False
    level = given_arguments(node, WARN_PARAMS, WARN).get("stacklevel")
    return level is not None and int_literal(level) == 2


def category_of(e: ast.expr) -> ast.expr | None:
    return e.value if isinstance(e, ast.Attribute) and e.attr == "category" else None


class WarnCalls(Forms):
    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        if name == WARN:
            self.program.internal((MODULE, WARN_TEXT), WARN)
            self.program.definition(node.func, (MODULE, WARN_TEXT))
        return None


class WarningForms(Transformer):
    def __init__(self, tree: ast.Module, callers: Callers, given: Expansion) -> None:
        self.classes = warning_classes(tree)
        self.callers = callers
        self.errors: Diagnostics = given.errors
        self.imported = given.libraries.imported(tree)
        self.within: list[ast.AST] = []
        self.entered: set[int] = set()
        self.matches = False

    def visit_scope(self, node: ast.AST) -> ast.AST:
        self.within.append(node)
        self.generic_visit(node)
        self.within.pop()
        if isinstance(node, ast.FunctionDef) and node in self.callers.told:
            take_caller(node)
        return node

    visit_FunctionDef = visit_AsyncFunctionDef = visit_Lambda = visit_scope

    def visit_With(self, node: ast.With) -> ast.With:
        for at, item in enumerate(node.items, 1):
            call = item.context_expr
            if isinstance(call, ast.Call) and reads_member(call.func, MODULE, CATCH):
                filters, rest = self.opened(call, item), node.items[at:]
                if filters and rest:
                    node.items = node.items[:at]
                    node.body = [placed(ast.With(rest, node.body), rest[0].context_expr)]
                node.body = [*filters, *node.body]
                if filters:
                    break
        self.generic_visit(node)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        kept = category_of(node.value) if node.attr == "__name__" else None
        self.generic_visit(node)
        if kept is None:
            return node
        return part_of(called("type", [part_of(kept, "message", node)], node), "__name__", node)

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        if self.callers.tells(node):
            line = node.func.end_lineno if isinstance(node.func, ast.Attribute) else node.lineno
            node.keywords.append(placed(ast.keyword(CALLER, self.place(node, line or node.lineno)), node))
        if calls_builtin(node, "issubclass") and len(node.args) == 2 and category_of(node.args[0]) is not None:
            kept = category_of(node.args[0])
            assert kept is not None
            return called("isinstance", [part_of(kept, "message", node), node.args[1]], node)
        if reads_member(node.func, MODULE, WARN):
            return self.warned(node)
        if reads_member(node.func, MODULE, SIMPLE) or reads_member(node.func, MODULE, FILTER):
            return self.filtered(node)
        if reads_member(node.func, MODULE, CATCH) and id(node) not in self.entered:
            self.errors.unsupported(node, ENTERED, ENTERED_ADVICE)
        return node

    def place(self, node: ast.AST, line: int) -> ast.expr:
        top = top_of(self.errors.tops, vars(node).get("file"))
        lines = top.text.split("\n")
        text = lines[line - 1].strip() if top.path and 0 < line <= len(lines) else ""
        module = "main" if self.imported and top.module == "__main__" else top.module
        return placed(ast.Tuple(constants_at((top.path or "<stdin>", line, text, module), node), ast.Load()), node)

    def category(self, e: ast.expr | None, otherwise: str, at: ast.AST) -> str:
        if e is None or is_none(e):
            return otherwise
        if not named(e, self.classes):
            self.errors.unsupported(at, CATEGORY, CATEGORY_ADVICE)
            return otherwise
        return e.id

    def warned(self, node: ast.Call) -> ast.expr:
        given = given_arguments(node, WARN_PARAMS, WARN)
        if "message" not in given or "source" in given:
            self.errors.unsupported(node, SOURCE, SOURCE_ADVICE)
            return node
        message = given["message"]
        category = given.get("category")
        written = isinstance(message, ast.JoinedStr) or string_literal(message) is not None
        made = isinstance(message, ast.Call) and named(message.func, self.classes)
        if not made and (written or not (category is None or is_none(category))):
            message = called(self.category(category, "UserWarning", node), [message], message)
        place = self.level(given.get("stacklevel"), node)
        return called_method(module_named(MODULE, node), WARN, [message, place], node)

    def level(self, level: ast.expr | None, node: ast.Call) -> ast.expr:
        wanted = 1 if level is None else int_literal(level)
        if wanted not in (1, 2):
            self.errors.unsupported(node, LEVEL, LEVEL_ADVICE)
        if wanted != 2:
            return self.place(node, node.lineno)
        if not self.within or self.within[-1] not in self.callers.told:
            self.errors.unsupported(node, UNCLEAR, UNCLEAR_ADVICE)
        return loaded(CALLER, node)

    def filtered(self, node: ast.Call) -> ast.expr:
        simple = reads_member(node.func, MODULE, SIMPLE)
        params = SIMPLE_PARAMS if simple else FILTER_PARAMS
        given = given_arguments(node, params, SIMPLE if simple else FILTER)
        name = self.category(given.get("category"), ROOT, node)
        texts = {p: self.pattern(given.get(p), node) for p in ("message", "module")}
        tests: list[ast.expr] = []
        if name != ROOT:
            tests.append(called("isinstance", [loaded(ERROR, node), loaded(name, node)], node))
        if texts["message"]:
            flags = part_of(module_named("re", node), "I", node)
            tests.append(self.matched(texts["message"], called("str", [loaded(ERROR, node)], node), [flags]))
        if texts["module"]:
            tests.append(self.matched(texts["module"], loaded(NAME, node), []))
        shown, zero, never = constants_at((f"{name}\n{texts['message']}\n{texts['module']}", 0, False), node)
        covers = lambda_of(node, [ERROR, NAME], conjunction(tests, node))
        wanted: list[ast.expr] = [given["action"], shown, covers] if "action" in given else []
        wanted += [given.get("lineno", zero), given.get("append", never)]
        return called_method(module_named(MODULE, node), SIMPLE, wanted, node)

    def pattern(self, e: ast.expr | None, node: ast.Call) -> str:
        text = "" if e is None else string_literal(e)
        if text is None:
            self.errors.unsupported(node, PATTERN, PATTERN_ADVICE)
        return text or ""

    def matched(self, pattern: str, text: ast.expr, flags: list[ast.expr]) -> ast.expr:
        self.matches = True
        found = called_method(module_named("re", text), "match", [*constants_at([pattern], text), text, *flags], text)
        return is_present(found, text)

    def opened(self, call: ast.Call, item: ast.withitem) -> list[ast.stmt]:
        given = given_arguments(call, CATCH_PARAMS, CATCH)
        record = given.pop("record", None)
        wanted = isinstance(record, ast.Constant) and record.value is True
        written = record is None or isinstance(record, ast.Constant)
        if call.args or "module" in given or not written or (item.optional_vars is not None and not wanted):
            self.errors.unsupported(call, ENTERED, ENTERED_ADVICE)
        self.entered.add(id(call))
        call.args, call.keywords = constants_at([wanted], call), []
        action = given.get("action")
        if action is None or is_none(action):
            return []
        keywords = [placed(ast.keyword(name, value), value) for name, value in given.items()]
        func = part_of(module_named(MODULE, call), SIMPLE, call)
        return [placed(ast.Expr(placed(ast.Call(func, [], keywords), call)), call)]


def lower_warnings(tree: ast.Module, given: Expansion) -> None:
    if not imports_module(tree, MODULE):
        return
    errors = given.errors
    unfold_imports(tree, MODULE, NAMES, errors)
    callers = find_callers(tree, asks_caller)
    for func in callers.unclear:
        errors.unsupported(func, UNCLEAR, UNCLEAR_ADVICE)
    forms = WarningForms(tree, callers, given)
    forms.visit(tree)
    if forms.matches:
        first = next(i for i, s in enumerate(tree.body) if isinstance(s, ast.Import))
        tree.body.insert(first, module_import("re", tree.body[first]))
    errors.settle(tree)
    given.program_only(tree, MODULE, OUTSIDE)

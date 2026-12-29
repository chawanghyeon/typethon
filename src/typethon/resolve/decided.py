import ast
import sys
from collections import Counter
from collections.abc import Callable, Container
from dataclasses import dataclass
from importlib import import_module
from operator import eq, ge, gt, le, lt, ne
from typing import Any

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, Diagnostics, Fix, error_at, help_only
from typethon.manifest import installed
from typethon.middle.library import Libraries
from typethon.resolve.declared_names import write_declared
from typethon.resolve.package_files import RESOURCES
from typethon.syntax.astutil import placed
from typethon.syntax.branches import handled
from typethon.syntax.calls import called_name
from typethon.syntax.expressions import dotted_name, named, string_literal
from typethon.syntax.imports import GUARD, Imported, imported_by, imports_in
from typethon.syntax.names import is_store
from typethon.syntax.new_nodes import called, constants_at
from typethon.syntax.scopes import Function, Shadowing
from typethon.syntax.statements import assigned_name, assigned_value, caught_classes, replaced_in
from typethon.syntax.substitution import Replaced
from typethon.syntax.walk import own_nodes, walk
from typethon.validate.exports import bound_by
from typethon.validate.imports import provided_modules
from typethon.validate.library_constants import literal, part_of

CHECKING = "TYPE_CHECKING"
MISSING = ("ImportError", "ModuleNotFoundError")
KEEPS_HANDLER = "keep what the `except` does"
COMPARED: dict[type[ast.cmpop], Callable[[Any, Any], bool]] = {
    ast.Eq: eq,
    ast.NotEq: ne,
    ast.Lt: lt,
    ast.LtE: le,
    ast.Gt: gt,
    ast.GtE: ge,
}


def is_type_checking(test: ast.expr) -> bool:
    return (isinstance(test, ast.Name) and test.id == CHECKING) or dotted_name(test) == f"typing.{CHECKING}"


def is_given(i: Imported, modules: Container[str]) -> bool:
    if not i.absolute or i.module not in modules:
        return False
    return i.whole or not of_python(i.module) or hasattr(import_module(i.module), i.name)


def of_python(module: str) -> bool:
    return module.partition(".")[0] in sys.stdlib_module_names


@dataclass(frozen=True)
class Place:
    libraries: Libraries
    errors: Diagnostics
    in_project: Callable[[Imported], bool]
    refusing: Callable[[Imported], str | None]
    packed: bool = False
    executable: bool = True

    def is_package(self, i: Imported) -> bool:
        root = i.module.partition(".")[0]
        given = {module.partition(".")[0] for module in provided_modules(self.libraries)}
        if not i.absolute or i.name == "*" or root in given or of_python(root) or self.in_project(i):
            return False
        return installed(i.module)

    def calls(self, i: Imported) -> bool:
        return not self.executable and self.is_package(i)

    def runs(self, i: Imported) -> str | None:
        if not i.absolute:
            return None
        if installed(i.module):
            return f"`{i.module}` is installed beside the Python that compiles this program"
        if self.packed and not of_python(i.module):
            return f"`{i.module}` may be installed where the wheel is used"
        return None


class Decided(Shadowing):
    def __init__(self, tree: ast.Module, place: Place) -> None:
        super().__init__()
        libraries, in_project = place.libraries, place.in_project
        self.place = place
        self.in_project = in_project
        self.modules = {*provided_modules(libraries), RESOURCES}
        self.stored = Counter(n.id for n in walk(tree) if is_store(n))
        own = {*self.stored, *(n.arg for n in walk(tree) if isinstance(n, ast.arg))}
        whole = [i for i in imports_in(tree) if i.whole and i.local not in own and not in_project(i)]
        self.whole = {i.path: i.module for i in whole if is_given(i, self.modules)}
        self.known: dict[str, bool] = {}
        self.facts = libraries.facts
        plain = [s for s in tree.body if not isinstance(s, ast.Import | ast.ImportFrom)]
        imported = {i.local for i in imports_in(tree) if in_project(i)}
        self.tops = imported | {name for s in plain for name in bound_by(s)}
        self.ends: set[ast.stmt] = set()

    def run(self, tree: ast.Module) -> None:
        body: list[ast.stmt] = []
        for node in tree.body:
            made = self.visit(node)
            body += made if isinstance(made, list) else [made]
            name, value = assigned_name(node), assigned_value(node)
            if name is not None and self.stored[name] == 1 and isinstance(value, ast.Constant):
                self.remember(name, value.value)
        tree.body = body or tree.body

    def remember(self, name: str, value: object) -> None:
        if isinstance(value, bool):
            self.known[name] = value

    def fact(self, e: ast.expr) -> object:
        if isinstance(e, ast.Subscript):
            return part_of(self.fact(e.value), e.slice)
        path = dotted_name(e) or ""
        own = self.hides(path) or path.partition(".")[0] in self.tops
        return None if own else self.facts.get(path)

    def compared(self, e: ast.Compare) -> bool | None:
        held = self.fact(e.left)
        if held is None or len(e.ops) != 1:
            return None
        other, op = literal(e.comparators[0]), type(e.ops[0])
        if op in (ast.In, ast.NotIn) and isinstance(other, tuple | list | set):
            return (held in other) is (op is ast.In)
        alike = type(other) is type(held)
        return COMPARED[op](held, other) if alike and op in COMPARED else None

    def tested_text(self, e: ast.Call) -> bool | None:
        named = isinstance(e.func, ast.Attribute) and e.func.attr == "startswith"
        held = self.fact(e.func.value) if isinstance(e.func, ast.Attribute) and named else None
        given = literal(e.args[0]) if len(e.args) == 1 and not e.keywords else None
        return held.startswith(given) if isinstance(held, str) and isinstance(given, str) else None

    def held_by_module(self, e: ast.Call) -> bool | None:
        if len(e.args) != 2 or e.keywords:
            return None
        module, name = self.whole.get(dotted_name(e.args[0]) or ""), string_literal(e.args[1])
        if module is None or name is None or not of_python(module):
            return None
        return hasattr(import_module(module), name)

    def answer(self, e: ast.expr) -> bool | None:
        if isinstance(e, ast.UnaryOp) and isinstance(e.op, ast.Not):
            inner = self.answer(e.operand)
            return None if inner is None else not inner
        if isinstance(e, ast.BoolOp):
            return self.joined([self.answer(v) for v in e.values], isinstance(e.op, ast.Or))
        if isinstance(e, ast.Compare):
            return self.compared(e)
        if isinstance(e, ast.Call):
            return self.held_by_module(e) if named(e.func, ("hasattr",)) else self.tested_text(e)
        name = self.visible(e, self.known)
        return None if name is None else self.known[name]

    def joined(self, answers: list[bool | None], ends: bool) -> bool | None:
        if ends in answers:
            return ends
        return None if None in answers else not ends

    def visit_Compare(self, node: ast.Compare) -> ast.expr:
        answer = self.compared(node)
        return node if answer is None else placed(ast.Constant(answer), node)

    def visit_IfExp(self, node: ast.IfExp) -> ast.expr:
        answer = self.answer(node.test)
        self.generic_visit(node)
        return node if answer is None else node.body if answer else node.orelse

    def visit_If(self, node: ast.If) -> ast.stmt | list[ast.stmt]:
        if is_type_checking(node.test):
            return self.for_types(node)
        answer = self.answer(node.test)
        self.generic_visit(node)
        if answer is None:
            return node
        return (node.body if answer else node.orelse) or placed(ast.Pass(), node)

    def for_types(self, node: ast.If) -> ast.stmt | list[ast.stmt]:
        rest = [made for s in node.orelse for made in self.each(s)]
        if not rest:
            return node
        imports: list[ast.stmt] = [s for s in node.body if isinstance(s, ast.Import | ast.ImportFrom)]
        node.body, node.orelse = imports, []
        return [node, *rest] if imports else rest

    def each(self, s: ast.stmt) -> list[ast.stmt]:
        made = self.visit(s)
        return made if isinstance(made, list) else [made]

    def available(self, i: Imported) -> bool:
        packaged = not self.place.packed and self.place.calls(i)
        return packaged or self.in_project(i) or is_given(i, self.modules)

    def absent(self, i: Imported) -> bool:
        return not self.available(i) and (i.module in self.modules or self.place.runs(i) is None)

    def refuse(self, node: ast.Try, i: Imported) -> None:
        errors = self.place.errors
        message = (
            f"{self.place.runs(i)}, so CPython runs this import and not the `except`, and typethon has no `{i.module}`"
        )
        edit = handled(errors.text_at(i.statement), node)
        fix = help_only(KEEPS_HANDLER) if edit is None else Fix(KEEPS_HANDLER, Applicability.UNSAFE, (edit,))
        errors.unresolved(i.statement, message, fix)

    def check_settled(self, imports: list[Imported]) -> None:
        for i in filter(self.in_project, imports):
            file = self.place.refusing(i)
            if file is not None:
                message = (
                    f"`{file}` raises ImportError as it loads, so CPython may run the `except`, and typethon settles "
                )
                message += "a `try` around imports when it compiles"
                advice = help_only("test in an `if` what that file tests, and import from both files above it")
                self.place.errors.record(error_at(i.statement, Code.INVALID_IMPORT, message, advice))

    def lacking(self, i: Imported) -> str | None:
        name = i.module.partition(".")[0]
        root = ast.alias(name)
        ours = not i.absolute or self.in_project(Imported(ast.Import([root]), root))
        return None if ours or installed(name) else name

    def handled_by(self, handler: ast.ExceptHandler, imports: list[Imported]) -> list[ast.stmt]:
        name = handler.name or ""
        read = next((n for s in handler.body for n in walk(s) if named(n, (name,))), None)
        if read is None:
            return handler.body
        first = next((i for i in imports if self.absent(i)), imports[0])
        package = self.lacking(first)
        if package is None and self.absent(first):
            message = f"`{name}` holds a text of CPython that is not known when the program is compiled"
            advice = help_only("write the text that the program needs in its place")
            self.place.errors.record(error_at(read, Code.UNSUPPORTED_SYNTAX, message, advice))
        text = constants_at([f"No module named {package!r}"], handler)
        return replaced_in(handler.body, Replaced({name: called(MISSING[1], text, handler)}))

    def visit_Try(self, node: ast.Try) -> ast.stmt | list[ast.stmt]:
        self.generic_visit(node)
        imports = [i for s in node.body for i in imported_by(s)]
        only = all(isinstance(s, ast.Import | ast.ImportFrom) for s in node.body) and not node.finalbody
        caught = [name for h in node.handlers for e in caught_classes(h) if (name := dotted_name(e)) is not None]
        if not only or len(node.handlers) != 1 or not caught or not set(caught) <= set(MISSING):
            return node
        if all(map(self.available, imports)):
            self.check_settled(imports)
            for s in node.body:
                vars(s)[GUARD] = None if node.orelse or len(node.body) > 1 else node
            return [*node.body, *node.orelse]
        if not any(map(self.absent, imports)):
            self.refuse(node, next(i for i in imports if not self.available(i)))
        taken = self.handled_by(node.handlers[0], imports)
        self.ends |= {s for s in taken[-1:] if isinstance(s, ast.Return | ast.Raise)}
        return taken

    def visit_FunctionDef(self, node: Function) -> ast.AST:
        self.scope(node)
        if isinstance(node, ast.FunctionDef):
            end = next((k for k, s in enumerate(node.body) if s in self.ends), len(node.body))
            node.body = node.body[: end + 1]
        return node


def refuses_to_load(tree: ast.Module) -> bool:
    raised = [n.exc for n in own_nodes(tree) if isinstance(n, ast.Raise) and n.exc is not None]
    return any(named(e, MISSING) or called_name(e) in MISSING for e in raised)


def decide(tree: ast.Module, place: Place) -> None:
    write_declared(tree)
    Decided(tree, place).run(tree)

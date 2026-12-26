import ast
import re
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics
from typethon.libraries.re.matches import MatchCalls, rows_in_turn, spread_tuples
from typethon.libraries.re.patterns import (
    FLAGS,
    MODULE,
    UNSUPPORTED_FLAGS,
    Compiled,
    Operation,
    Registry,
    fail,
)
from typethon.libraries.re.prelude import LAST, bytes_source, findall_source
from typethon.libraries.re.regex_compile import compile_template
from typethon.libraries.re.run_time import RunTime, owned_iterator, plain_functions
from typethon.middle.natives import built
from typethon.syntax.astutil import anchor_of, placed
from typethon.syntax.expressions import named, takes_slice
from typethon.syntax.import_forms import unfold_imports, whole_names
from typethon.syntax.new_nodes import called, constant_list, loaded
from typethon.syntax.statements import after_imports, replaced_in
from typethon.syntax.walk import own_nodes, walk
from typethon.validate.class_shape import constant

CLASSES = {"Pattern": "RePattern", "Match": "ReMatch", "error": "ReError", "PatternError": "ReError"}
MODES = {"match": 0, "fullmatch": 1, "search": 2}
PID = "$pid"
OF_BYTES = {"Pattern": "ReBytesPattern", "Match": "ReBytesMatch"}
SHOWN = {found[kind]: f"re.{kind}" for kind in OF_BYTES for found in (CLASSES, OF_BYTES)}
SHOWN["ReError"] = f"re.{re.error.__name__}"


def without_import(stmt: ast.stmt) -> tuple[ast.stmt | None, bool]:
    if isinstance(stmt, ast.ImportFrom) and stmt.module == "re":
        names = ", ".join(f"`re.{a.name}`" for a in stmt.names)
        raise fail(Code.UNRESOLVED_IMPORT, stmt, f"{names} is not available in typethon, or its name is defined again")
    if not isinstance(stmt, ast.Import) or all(a.name != "re" for a in stmt.names):
        return stmt, False
    stmt.names = [a for a in stmt.names if a.name != "re"]
    return (stmt if stmt.names else None), True


class Rewriter(MatchCalls):
    def __init__(self, tree: ast.Module, errors: Diagnostics, registry: Registry) -> None:
        super().__init__(tree, errors, registry)
        self.rows = rows_in_turn(tree, self.turns)
        self.widths: set[tuple[int, bool]] = set()
        self.bytes_named = False
        self.run_time = RunTime(plain_functions(tree))

    def static_statement(self, stmt: ast.stmt) -> bool:
        found = constant(stmt)
        known = None if found is None else self.frames[0].known.get(found[0])
        return known is not None and known.pid is not None

    def of(self, pid: int, name: str, args: list[ast.expr], at: ast.AST) -> ast.Call:
        return called(f"$reb_{name}" if self.registry.of_bytes(pid) else f"$re_{name}", args, at)

    def pattern_object(self, pid: int, at: ast.AST) -> ast.Call:
        of_bytes = self.registry.of_bytes(pid)
        self.run_time.objects = self.run_time.objects or not of_bytes
        return called((OF_BYTES if of_bytes else CLASSES)["Pattern"], [], at, **{PID: self.number(pid, at)})

    def given(self, args: dict[str, ast.expr], key: str, default: int, at: ast.AST) -> ast.expr:
        return self.expression(args[key]) if key in args else self.number(default, at)

    def positioned(self, node: ast.Call, pid: int, args: dict[str, ast.expr]) -> list[ast.expr]:
        return [
            self.number(pid, node),
            self.expression(args["string"]),
            self.given(args, "pos", 0, node),
            self.given(args, "endpos", LAST, node),
        ]

    def make_match(self, node: ast.Call, pid: int, args: dict[str, ast.expr]) -> ast.expr:
        assert isinstance(node.func, ast.Attribute)
        mode = self.number(MODES[node.func.attr], node)
        return self.of(pid, "first", [*self.positioned(node, pid, args), mode], node)

    make_search = make_fullmatch = make_match

    def make_finditer(self, node: ast.Call, pid: int, args: dict[str, ast.expr]) -> ast.expr:
        return self.of(pid, "iter", self.positioned(node, pid, args), node)

    def make_findall(self, node: ast.Call, pid: int, args: dict[str, ast.expr]) -> ast.expr:
        groups = self.registry.found[pid].groups
        if groups < 2:
            return self.of(pid, "findall1", [*self.positioned(node, pid, args), self.number(groups, node)], node)
        if node in self.rows:
            return self.of(pid, "findalln", self.positioned(node, pid, args), node)
        self.widths.add((groups, self.registry.of_bytes(pid)))
        return self.of(pid, f"findall{groups}", self.positioned(node, pid, args), node)

    def make_split(self, node: ast.Call, pid: int, args: dict[str, ast.expr]) -> ast.expr:
        name = "split_all" if self.registry.groups(frozenset({pid})).all_certain else "splitg"
        parts = [self.number(pid, node), self.expression(args["string"]), self.given(args, "maxsplit", 0, node)]
        return self.of(pid, name, parts, node)

    def make_subn(self, node: ast.Call, pid: int, args: dict[str, ast.expr]) -> ast.expr:
        repl, string = args["repl"], self.expression(args["string"])
        count = self.given(args, "count", 0, node)
        text = self.text_of(repl)
        of_bytes = self.registry.of_bytes(pid)
        if text is None:
            if not of_bytes:
                self.run_time.replaces(repl)
            return self.of(pid, "subn_f", [self.number(pid, node), self.expression(repl), string, count], node)
        if isinstance(text, bytes) != of_bytes:
            raise fail(Code.INVALID_ARGUMENT_TYPE, repl, "a pattern and its replacement are both `str` or both `bytes`")
        literals, groups = compile_template(text, self.registry.found[pid], repl)
        parts = [constant_list(literals, repl), constant_list(groups, repl)]
        return self.of(pid, "subn_t", [self.number(pid, node), string, *parts, count], node)

    def make_sub(self, node: ast.Call, pid: int, args: dict[str, ast.expr]) -> ast.expr:
        both = self.make_subn(node, pid, args)
        return placed(ast.Subscript(both, self.number(0, node), ast.Load()), node)

    def operation(self, node: ast.Call, found: Operation) -> ast.expr:
        make: Callable[[ast.Call, int, dict[str, ast.expr]], ast.expr] = getattr(self, f"make_{found.name}")
        return make(node, found.pid, found.args)

    def module_call(self, node: ast.Call, func: ast.Attribute) -> ast.expr:
        name = func.attr
        if name not in MODULE:
            raise fail(Code.UNSUPPORTED_SYNTAX, func, f"`re.{name}` is not available in typethon")
        args = self.module_args(node, name)
        if name == "escape":
            return called("$re_escape", [self.expression(args["pattern"])], node)
        pid = self.pattern_id(args)
        if pid is None:
            return self.run_time.call(node, name, {key: self.expression(value) for key, value in args.items()})
        return self.pattern_object(pid, node)

    def visit(self, node: ast.AST) -> ast.AST:
        with self.errors.within(node):
            return super().visit(node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        func = node.func
        if isinstance(func, ast.Attribute):
            found = self.operation_of(node)
            if found is not None:
                return self.operation(node, found)
            if self.is_re(func.value):
                return self.module_call(node, func)
            read = self.match_call(node, func)
            if read is not None:
                return read
            self.run_time.calls(node, func.attr)
        for a in node.args:
            if isinstance(a, ast.Starred):
                self.unfold_map(a)
        self.generic_visit(node)
        node.args = spread_tuples(node.args)
        return owned_iterator(node)

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if self.is_re(node.value):
            return self.module_attribute(node)
        pid = self.pattern_of(node.value)
        if pid is not None and node.attr in ("groups", "flags", "pattern"):
            regex = self.registry.found[pid]
            value = {"groups": regex.groups, "flags": regex.flags, "pattern": regex.pattern}[node.attr]
            return placed(ast.Constant(value), node)
        self.generic_visit(node)
        return node

    def module_attribute(self, node: ast.Attribute) -> ast.expr:
        name = node.attr
        self.run_time.objects = self.run_time.objects or name == "Pattern"
        if name in CLASSES:
            return placed(ast.Name(CLASSES[name], ast.Load()), node)
        if name == "escape":
            return loaded("$re_escape", node)
        flags = self.flag_named(node)
        if flags is None:
            raise fail(Code.UNSUPPORTED_SYNTAX, node, f"`re.{name}` is not available, or is not called here")
        return placed(ast.Constant(flags), node)

    def class_named(self, node: ast.Attribute, of_bytes: bool) -> ast.expr:
        if not of_bytes:
            return self.module_attribute(node)
        self.bytes_named = True
        return placed(ast.Name(OF_BYTES[node.attr], ast.Load()), node)

    def source(self) -> str:
        read = self.bytes_named or any(map(self.registry.of_bytes, range(len(self.registry.found))))
        rows = "".join(findall_source(count, of_bytes) for count, of_bytes in sorted(self.widths))
        return self.run_time.source() + (bytes_source() if read else "") + rows

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        value = node.value
        if isinstance(value, ast.Attribute) and self.is_re(value.value) and value.attr in ("Pattern", "Match"):
            return self.class_named(value, named(node.slice, ("bytes",)))
        groups = self.groups_known(value) if isinstance(node.ctx, ast.Load) else None
        if groups is not None and not takes_slice(node):
            return self.group_item(value, node.slice, groups, node)
        self.generic_visit(node)
        return node

    def visit_Name(self, node: ast.Name) -> ast.expr:
        if isinstance(node.ctx, ast.Load):
            found = self.binding(node.id)
            if found is not None and found[0] is self.frames[0] and found[1] is not None and found[1].pid is not None:
                return self.pattern_object(found[1].pid, node)
            if node.id == "re" and found is None:
                raise fail(Code.UNSUPPORTED_SYNTAX, node, "`re` is used only as `re.NAME`")
        return node

    def scoped(self, node: ast.FunctionDef | ast.AsyncFunctionDef | ast.Lambda) -> ast.AST:
        params = [a.arg for a in walk(node.args) if isinstance(a, ast.arg)]
        self.enter(own_nodes(node), params)
        self.generic_visit(node)
        self.frames.pop()
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
        return self.scoped(node)

    def visit_AsyncFunctionDef(self, node: ast.AsyncFunctionDef) -> ast.AST:
        return self.scoped(node)

    def visit_Lambda(self, node: ast.Lambda) -> ast.AST:
        return self.scoped(node)


def take_imports(tree: ast.Module, errors: Diagnostics) -> bool:
    found = False
    kept: list[ast.stmt] = []
    for stmt in tree.body:
        with errors.within(stmt):
            left, taken = without_import(stmt)
            found = found or taken
            kept += [] if left is None else [left]
    tree.body = kept
    return found


def lower_re(tree: ast.Module, errors: Diagnostics) -> Compiled | None:
    known = len(errors.found)
    unfold_imports(tree, "re", {*MODULE, *FLAGS, *UNSUPPORTED_FLAGS, *CLASSES}, errors)
    whole = whole_names(tree)
    if not take_imports(tree, errors):
        return None
    errors.shown |= SHOWN
    registry = Registry()
    rewriter = Rewriter(tree, errors, registry)
    module = rewriter.enter(own_nodes(tree), [])
    if "re" in module.names & whole:
        with errors.within():
            raise fail(Code.NAME_CONFLICT, anchor_of(tree.body), "`re` is the standard module's name")
    kept: list[ast.stmt] = []
    for stmt in tree.body:
        if not rewriter.static_statement(stmt):
            kept += replaced_in([stmt], rewriter)
    at = after_imports(kept)
    kept[at:at] = built(rewriter.source(), anchor_of(kept))
    tree.body = kept
    errors.settle_after(known, tree)
    return Compiled(tuple(registry.found))

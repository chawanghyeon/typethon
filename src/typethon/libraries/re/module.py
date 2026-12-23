import ast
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
from typethon.libraries.re.prelude import LAST, findall_source
from typethon.libraries.re.regex_compile import compile_template
from typethon.libraries.re.run_time import RunTime, owned_iterator, plain_functions
from typethon.middle.natives import built
from typethon.syntax.astutil import (
    after_imports,
    anchor_of,
    called,
    constant_list,
    int_literal,
    own_nodes,
    placed,
    replaced_in,
    takes_slice,
)
from typethon.syntax.import_forms import unfold_imports
from typethon.syntax.walk import walk
from typethon.validate.class_shape import constant

CLASSES = {"Pattern": "RePattern", "Match": "ReMatch", "error": "ReError", "PatternError": "ReError"}
MODES = {"match": 0, "fullmatch": 1, "search": 2}
NAMED = ("group", "start", "end", "span")
STANDS_IN = "RePattern"
SHOWN = {"RePattern": "re.Pattern", "ReMatch": "re.Match"}


def is_zero(e: ast.expr) -> bool:
    return int_literal(e) == 0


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
        self.widths: set[int] = set()
        self.run_time = RunTime(plain_functions(tree))

    def static_statement(self, stmt: ast.stmt) -> bool:
        found = constant(stmt)
        known = None if found is None else self.frames[0].known.get(found[0])
        return known is not None and known.pid is not None

    def pattern_object(self, pid: int, at: ast.AST) -> ast.Call:
        self.run_time.objects = True
        return called(STANDS_IN, [self.number(pid, at)], at)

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
        return called("$re_first", [*self.positioned(node, pid, args), mode], node)

    make_search = make_fullmatch = make_match

    def make_finditer(self, node: ast.Call, pid: int, args: dict[str, ast.expr]) -> ast.expr:
        return called("$re_iter", self.positioned(node, pid, args), node)

    def make_findall(self, node: ast.Call, pid: int, args: dict[str, ast.expr]) -> ast.expr:
        groups = self.registry.found[pid].groups
        if groups < 2:
            return called("$re_findall1", [*self.positioned(node, pid, args), self.number(groups, node)], node)
        if node in self.rows:
            return called("$re_findalln", self.positioned(node, pid, args), node)
        self.widths.add(groups)
        return called(f"$re_findall{groups}", self.positioned(node, pid, args), node)

    def make_split(self, node: ast.Call, pid: int, args: dict[str, ast.expr]) -> ast.expr:
        name = "$re_split_all" if self.registry.groups(frozenset({pid})).all_certain else "$re_splitg"
        parts = [self.number(pid, node), self.expression(args["string"]), self.given(args, "maxsplit", 0, node)]
        return called(name, parts, node)

    def make_subn(self, node: ast.Call, pid: int, args: dict[str, ast.expr]) -> ast.expr:
        repl, string = args["repl"], self.expression(args["string"])
        count = self.given(args, "count", 0, node)
        text = self.text_of(repl)
        if text is None:
            self.run_time.replaces(repl)
            return called("$re_subn_f", [self.number(pid, node), self.expression(repl), string, count], node)
        literals, groups = compile_template(text, self.registry.found[pid], repl)
        parts = [constant_list(literals, repl), constant_list(groups, repl)]
        return called("$re_subn_t", [self.number(pid, node), string, *parts, count], node)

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
            self.renamed_method(node, func)
            self.run_time.calls(node, func.attr)
        for a in node.args:
            if isinstance(a, ast.Starred):
                self.unfold_map(a)
        self.generic_visit(node)
        node.args = spread_tuples(node.args)
        return owned_iterator(node)

    def renamed_method(self, node: ast.Call, func: ast.Attribute) -> None:
        if node.keywords or len(node.args) > 1:
            return
        if func.attr == "group" and all(is_zero(a) for a in node.args):
            func.attr, node.args = "whole", []
        elif func.attr in NAMED and node.args and self.text_of(node.args[0]) is not None:
            func.attr += "_named"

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
        flags = self.flag_named(node)
        if flags is None:
            raise fail(Code.UNSUPPORTED_SYNTAX, node, f"`re.{name}` is not available, or is not called here")
        return placed(ast.Constant(flags), node)

    def visit_Subscript(self, node: ast.Subscript) -> ast.expr:
        value = node.value
        if isinstance(value, ast.Attribute) and self.is_re(value.value) and value.attr in ("Pattern", "Match"):
            return self.module_attribute(value)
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
    unfold_imports(tree, "re", {*MODULE, *FLAGS, *UNSUPPORTED_FLAGS, *CLASSES})
    if not take_imports(tree, errors):
        return None
    errors.shown |= SHOWN
    registry = Registry()
    rewriter = Rewriter(tree, errors, registry)
    module = rewriter.enter(own_nodes(tree), [])
    if "re" in module.names:
        with errors.within():
            raise fail(Code.NAME_CONFLICT, anchor_of(tree.body), "`re` is the standard module's name")
    kept: list[ast.stmt] = []
    for stmt in tree.body:
        if not rewriter.static_statement(stmt):
            kept += replaced_in([stmt], rewriter)
    rows = "".join(map(findall_source, sorted(rewriter.widths)))
    at = after_imports(kept)
    kept[at:at] = built(rewriter.run_time.source() + rows, anchor_of(kept))
    tree.body = kept
    if len(errors.found) > known:
        errors.abort_if_errors()
    return Compiled(tuple(registry.found))

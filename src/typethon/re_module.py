import ast
from collections import Counter
from collections.abc import Callable
from dataclasses import dataclass, field

from typethon.astutil import (
    after_imports,
    anchor_of,
    called,
    constant_list,
    defines,
    global_names,
    int_literal,
    own_nodes,
    placed,
    replaced_in,
    source_text,
    string_literal,
    union_parts,
)
from typethon.class_shape import constant
from typethon.codes import Code
from typethon.errors import CompileError, Diagnostics, error_at, help_only
from typethon.import_forms import given_arguments, unfold_imports
from typethon.natives import built
from typethon.re_prelude import IMPORTS, LAST, PRELUDE
from typethon.regex_compile import (
    ASCII,
    DOTALL,
    IGNORECASE,
    MULTILINE,
    UNICODE,
    VERBOSE,
    Regex,
    compile_regex,
    compile_template,
)

FLAGS = {
    "NOFLAG": 0,
    "I": IGNORECASE,
    "IGNORECASE": IGNORECASE,
    "M": MULTILINE,
    "MULTILINE": MULTILINE,
    "S": DOTALL,
    "DOTALL": DOTALL,
    "X": VERBOSE,
    "VERBOSE": VERBOSE,
    "A": ASCII,
    "ASCII": ASCII,
    "U": UNICODE,
    "UNICODE": UNICODE,
}
UNSUPPORTED_FLAGS = ("L", "LOCALE", "T", "TEMPLATE", "DEBUG")
CLASSES = {"Pattern": "RePattern", "Match": "ReMatch", "error": "ReError", "PatternError": "ReError"}
MODES = {"match": 0, "fullmatch": 1, "search": 2}
NAMED = ("group", "start", "end", "span")
STANDS_IN = "RePattern"


@dataclass(frozen=True)
class Signature:
    params: tuple[str, ...]
    required: int


SEARCHING = Signature(("pattern", "string", "flags"), 2)
SUBSTITUTING = Signature(("pattern", "repl", "string", "count", "flags"), 3)
POSITIONED = Signature(("string", "pos", "endpos"), 1)
SUBSTITUTED = Signature(("repl", "string", "count"), 2)
MODULE = {
    "compile": Signature(("pattern", "flags"), 1),
    "match": SEARCHING,
    "search": SEARCHING,
    "fullmatch": SEARCHING,
    "finditer": SEARCHING,
    "findall": SEARCHING,
    "split": Signature(("pattern", "string", "maxsplit", "flags"), 2),
    "sub": SUBSTITUTING,
    "subn": SUBSTITUTING,
    "escape": Signature(("pattern",), 1),
}
METHODS = {
    "match": POSITIONED,
    "search": POSITIONED,
    "fullmatch": POSITIONED,
    "finditer": POSITIONED,
    "findall": POSITIONED,
    "split": Signature(("string", "maxsplit"), 1),
    "sub": SUBSTITUTED,
    "subn": SUBSTITUTED,
}


@dataclass
class Known:
    text: str | None = None
    flags: int | None = None
    pid: int | None = None


@dataclass
class Frame:
    names: set[str]
    known: dict[str, Known] = field(default_factory=dict)


class Registry:
    def __init__(self) -> None:
        self.keys: dict[tuple[str, int], int] = {}
        self.found: list[Regex] = []

    def pid(self, text: str, flags: int, node: ast.AST) -> int:
        key = (text, flags)
        if key not in self.keys:
            self.found.append(compile_regex(text, node, flags, rust=False))
            self.keys[key] = len(self.found) - 1
        return self.keys[key]


def fail(code: Code, node: ast.AST, message: str, advice: str | None = None) -> CompileError:
    return error_at(node, code, message, None if advice is None else help_only(advice))


def binds(n: ast.AST) -> list[str]:
    if isinstance(n, ast.Name) and not isinstance(n.ctx, ast.Load):
        return [n.id]
    if defines(n):
        return [n.name]
    if isinstance(n, ast.ExceptHandler | ast.MatchAs | ast.MatchStar):
        return [n.name] if n.name else []
    if isinstance(n, ast.MatchMapping):
        return [n.rest] if n.rest else []
    if isinstance(n, ast.alias):
        return [(n.asname or n.name).partition(".")[0]]
    return []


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


class Rewriter(ast.NodeTransformer):
    def __init__(self, tree: ast.Module, errors: Diagnostics, registry: Registry) -> None:
        self.errors = errors
        self.registry = registry
        self.frames: list[Frame] = []
        self.declared = global_names(ast.walk(tree))

    def enter(self, nodes: list[ast.AST], params: list[str]) -> Frame:
        stores: Counter[str] = Counter(params)
        simple: dict[str, ast.expr] = {}
        for n in nodes:
            stores.update(binds(n))
            found = constant(n)
            if found is not None:
                simple[found[0]] = found[1].value
        local = global_names(nodes)
        frame = Frame({n for n in stores if n not in local or not self.frames})
        self.frames.append(frame)
        for name, value in sorted(simple.items(), key=lambda item: item[1].lineno):
            if stores[name] == 1 and name not in self.declared:
                with self.errors.within(value):
                    self.learn(frame, name, value)
        return frame

    def learn(self, frame: Frame, name: str, value: ast.expr) -> None:
        pid = self.pattern_of(value)
        text = None if pid is not None else self.text_of(value)
        flags = None if pid is not None or text is not None else self.flags_of(value)
        if pid is not None or text is not None or flags is not None:
            frame.known[name] = Known(text, flags, pid)

    def binding(self, name: str) -> tuple[Frame, Known | None] | None:
        for frame in reversed(self.frames):
            if name in frame.names:
                return frame, frame.known.get(name)
        return None

    def known(self, name: str) -> Known | None:
        found = self.binding(name)
        return None if found is None else found[1]

    def is_re(self, e: ast.expr) -> bool:
        return isinstance(e, ast.Name) and e.id == "re" and self.binding("re") is None

    def static_statement(self, stmt: ast.stmt) -> bool:
        found = constant(stmt)
        known = None if found is None else self.frames[0].known.get(found[0])
        return known is not None and known.pid is not None

    def text_of(self, e: ast.expr) -> str | None:
        text = string_literal(e)
        if text is not None:
            return text
        if isinstance(e, ast.Name):
            known = self.known(e.id)
            return None if known is None else known.text
        if isinstance(e, ast.BinOp) and isinstance(e.op, ast.Add):
            left, right = self.text_of(e.left), self.text_of(e.right)
            return None if left is None or right is None else left + right
        return None

    def flag_named(self, e: ast.Attribute) -> int | None:
        if e.attr in UNSUPPORTED_FLAGS:
            raise fail(Code.UNSUPPORTED_SYNTAX, e, f"`re.{e.attr}` is not supported; the flags are I, M, S, X, A and U")
        return FLAGS.get(e.attr)

    def flags_of(self, e: ast.expr) -> int | None:
        if (number := int_literal(e)) is not None:
            return number
        if isinstance(e, ast.Attribute) and self.is_re(e.value):
            return self.flag_named(e)
        if isinstance(e, ast.Name):
            known = self.known(e.id)
            return None if known is None else known.flags
        parts = [self.flags_of(part) for part in union_parts(e) or ()]
        known_parts = [part for part in parts if part is not None]
        return known_parts[0] | known_parts[1] if len(known_parts) == 2 else None

    def computed(self, node: ast.expr) -> CompileError:
        message = f"the pattern `{source_text(node)}` is known only when the program runs"
        return fail(
            Code.UNSUPPORTED_SYNTAX,
            node,
            message,
            "typethon compiles a pattern before the program runs: write it as a string literal or a module constant",
        )

    def pattern_of(self, e: ast.expr) -> int | None:
        if isinstance(e, ast.Name):
            known = self.known(e.id)
            return None if known is None else known.pid
        if not (isinstance(e, ast.Call) and isinstance(e.func, ast.Attribute) and self.is_re(e.func.value)):
            return None
        if e.func.attr != "compile":
            return None
        return self.pattern_id(e, self.bound_args(e, MODULE["compile"], "re.compile"))

    def pattern_id(self, node: ast.Call, args: dict[str, ast.expr]) -> int:
        given, flags = args["pattern"], args.get("flags")
        inner = self.pattern_of(given)
        if inner is not None:
            if flags is not None and self.flags_of(flags) != 0:
                raise fail(Code.INVALID_ARGUMENTS, flags, "flags cannot be given with a compiled pattern")
            return inner
        text = self.text_of(given)
        if text is None:
            raise self.computed(given)
        value = 0 if flags is None else self.flags_of(flags)
        if value is None:
            raise fail(Code.UNSUPPORTED_SYNTAX, flags or node, "the flags must be written as `re.I | re.M`, constants")
        return self.registry.pid(text, value, given)

    def bound_args(self, node: ast.Call, signature: Signature, label: str) -> dict[str, ast.expr]:
        found = given_arguments(node, signature.params, label)
        missing = [p for p in signature.params[: signature.required] if p not in found]
        if missing:
            raise fail(Code.INVALID_ARGUMENTS, node, f"`{label}` is missing `{missing[0]}`")
        return found

    def number(self, value: int, at: ast.AST) -> ast.expr:
        return placed(ast.Constant(value), at)

    def pattern_object(self, pid: int, at: ast.AST) -> ast.Call:
        return called(STANDS_IN, [self.number(pid, at)], at)

    def given(self, args: dict[str, ast.expr], key: str, default: int, at: ast.AST) -> ast.expr:
        return self.expression(args[key]) if key in args else self.number(default, at)

    def expression(self, e: ast.expr) -> ast.expr:
        made = self.visit(e)
        assert isinstance(made, ast.expr)
        return made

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
        if groups > 1:
            return called("$re_findalln", self.positioned(node, pid, args), node)
        return called("$re_findall1", [*self.positioned(node, pid, args), self.number(groups, node)], node)

    def make_split(self, node: ast.Call, pid: int, args: dict[str, ast.expr]) -> ast.expr:
        name = "$re_split0" if self.registry.found[pid].groups == 0 else "$re_splitg"
        parts = [self.number(pid, node), self.expression(args["string"]), self.given(args, "maxsplit", 0, node)]
        return called(name, parts, node)

    def make_subn(self, node: ast.Call, pid: int, args: dict[str, ast.expr]) -> ast.expr:
        repl, string = args["repl"], self.expression(args["string"])
        count = self.given(args, "count", 0, node)
        text = self.text_of(repl)
        if text is None:
            return called("$re_subn_f", [self.number(pid, node), self.expression(repl), string, count], node)
        literals, groups = compile_template(text, self.registry.found[pid], repl)
        parts = [constant_list(literals, repl), constant_list(groups, repl)]
        return called("$re_subn_t", [self.number(pid, node), string, *parts, count], node)

    def make_sub(self, node: ast.Call, pid: int, args: dict[str, ast.expr]) -> ast.expr:
        both = self.make_subn(node, pid, args)
        return placed(ast.Subscript(both, self.number(0, node), ast.Load()), node)

    def operation(self, node: ast.Call, name: str, pid: int, args: dict[str, ast.expr]) -> ast.expr:
        make: Callable[[ast.Call, int, dict[str, ast.expr]], ast.expr] = getattr(self, f"make_{name}")
        return make(node, pid, args)

    def module_call(self, node: ast.Call, func: ast.Attribute) -> ast.expr:
        name = func.attr
        if name not in MODULE:
            raise fail(Code.UNSUPPORTED_SYNTAX, func, f"`re.{name}` is not available in typethon")
        args = self.bound_args(node, MODULE[name], f"re.{name}")
        if name == "escape":
            return called("$re_escape", [self.expression(args["pattern"])], node)
        pid = self.pattern_id(node, args)
        return self.pattern_object(pid, node) if name == "compile" else self.operation(node, name, pid, args)

    def pattern_call(self, node: ast.Call, func: ast.Attribute, pid: int) -> ast.expr:
        args = self.bound_args(node, METHODS[func.attr], f"Pattern.{func.attr}")
        return self.operation(node, func.attr, pid, args)

    def visit(self, node: ast.AST) -> ast.AST:
        with self.errors.within(node):
            return super().visit(node)
        return node

    def visit_Call(self, node: ast.Call) -> ast.expr:
        func = node.func
        if isinstance(func, ast.Attribute):
            if self.is_re(func.value):
                return self.module_call(node, func)
            pid = self.pattern_of(func.value)
            if pid is not None and func.attr in METHODS:
                return self.pattern_call(node, func, pid)
            self.renamed_method(node, func)
        self.generic_visit(node)
        return node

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

    def scoped(self, node: ast.FunctionDef | ast.Lambda) -> ast.AST:
        params = [a.arg for a in ast.walk(node.args) if isinstance(a, ast.arg)]
        self.enter(own_nodes(node), params)
        self.generic_visit(node)
        self.frames.pop()
        return node

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.AST:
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


def lower_re(tree: ast.Module, errors: Diagnostics) -> list[Regex] | None:
    known = len(errors.found)
    unfold_imports(tree, "re", {*MODULE, *FLAGS, *UNSUPPORTED_FLAGS, *CLASSES})
    if not take_imports(tree, errors):
        return None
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
    at = after_imports(kept)
    kept[at:at] = built(IMPORTS + PRELUDE, anchor_of(kept))
    tree.body = kept
    if len(errors.found) > known:
        errors.abort_if_errors()
    return registry.found

import ast
from collections.abc import Callable

from typethon.diagnostics.errors import Span, span_of
from typethon.middle.function_names import starts
from typethon.middle.program import Collect, Func, FunctionValue, InstanceOf, NestedDef, Program, Steps, Var
from typethon.middle.types import BOOL, NONE, Kind, Mode, NeverT, diverges, immutable, is_copy, lent_empty
from typethon.mir.body import (
    Assign,
    BasicBlock,
    Body,
    Constant,
    Copy,
    Deref,
    Drop,
    Fits,
    LocalDecl,
    MissingReturn,
    Place,
    Raise,
    RefKind,
    Resume,
    Return,
    Use,
    Yield,
)
from typethon.mir.build_assign import assign_value, stmt_Assign, stmt_AugAssign, stmt_Delete
from typethon.mir.build_await import into_Await
from typethon.mir.build_calls import call_expr, into_Call
from typethon.mir.build_checks import check_all_bounds
from typethon.mir.build_cursors import stmt_For
from typethon.mir.build_displays import (
    into_Dict,
    into_FunctionValue,
    into_JoinedStr,
    into_List,
    into_ListComp,
    into_Set,
    stmt_Collect,
    stmt_Steps,
)
from typethon.mir.build_exprs import (
    into_Attribute,
    into_BinOp,
    into_BoolOp,
    into_Compare,
    into_Constant,
    into_IfExp,
    into_Name,
    into_NamedExpr,
    into_Subscript,
    into_UnaryOp,
)
from typethon.mir.build_loops import stmt_Break, stmt_Continue, stmt_While
from typethon.mir.build_places import (
    address,
    binds_late,
    borrow,
    branches,
    condition,
    operand_of,
    place_of,
    split,
    temp_place,
    value_of,
    write_none,
)
from typethon.mir.build_raises import stmt_Raise, stmt_Try
from typethon.mir.build_scopes import build_block, end_statement, leave_scopes, released
from typethon.mir.build_state import BodyBuilder, Entries
from typethon.syntax.astutil import source_text
from typethon.syntax.expressions import true_constant
from typethon.syntax.walk import own_nodes

CHANGEABLE = (Kind.LOOP, Kind.BORROW, Kind.GLOBAL)


def declared(func: Func, name: str, var: Var) -> LocalDecl:
    kind = var.kind
    ref = None
    if var.kind is Kind.INOUT or (var.kind in CHANGEABLE and name in func.mutable_borrows):
        ref = RefKind.MUT
    elif var.kind in (Kind.LOOP, Kind.BORROW) or (reads_only(func, var.kind) and not is_copy(var.type)):
        ref = RefKind.SHARED
    return LocalDecl(var.type, kind, var.name, var.name, ref, name in func.lent)


def reads_only(func: Func, kind: Kind) -> bool:
    return kind in (Kind.READ, Kind.CAPTURE) or (kind is Kind.GLOBAL and not starts(func.name))


def rebound(b: BodyBuilder) -> list[str]:
    node = b.func.node
    stored = {
        b.prog.bindings.key(n) for n in own_nodes(node) if isinstance(n, ast.Name) and isinstance(n.ctx, ast.Store)
    }
    held = [p.name for p in b.func.params if p.mode is Mode.READ and p.name in stored and not p.captured]
    return [name for name in held if immutable(b.func.vars[name].type) and b.locals[b.vars[name]].ref]


def start_own(b: BodyBuilder, name: str) -> None:
    var, lent, where = b.func.vars[name], b.vars[name], span_of(b.func.node)
    b.vars[name] = len(b.locals)
    b.locals.append(LocalDecl(var.type, Kind.LOCAL, var.name, var.name))
    b.push(Assign(Place(b.vars[name]), Use(Copy(Place(lent, (Deref(),)))), where))


def new_builder(prog: Program, func: Func) -> BodyBuilder:
    result = LocalDecl(func.returned, Kind.RETURN, f"the value {func.name} returns")
    if func.lends:
        result.ref = RefKind.SHARED
        result.nullable = lent_empty(func.returned)
    decls = [result, *(declared(func, name, var) for name, var in func.vars.items())]
    numbers = {name: number for number, name in enumerate(func.vars, 1)}
    finalizing = any(f"{name}.__del__" in prog.funcs for name in prog.classes)
    b = BodyBuilder(prog, func, ENTRIES, decls, numbers, finalizing)
    for name in rebound(b):
        start_own(b, name)
    return b


def build_body(prog: Program, func: Func) -> Body:
    b, node = new_builder(prog, func), func.node
    b.assert_holds(Fits("Stack", ()), "stack", "maximum recursion depth exceeded", span_of(node), "RecursionError")
    build_block(b, node.body)
    if func.returned == NONE and not diverges(func.ret):
        b.returns.append(b.current)
    else:
        b.terminate(MissingReturn(span_of(node)))
    b.current = b.jump_to_new(b.returns)
    owned = [local for local, decl in enumerate(b.locals) if decl.owns_heap]
    drops = [Drop(Place(local), span_of(node)) for local in released(b, owned)]
    kept = [d for d in drops if b.locals[d.place.local].kind not in (Kind.GLOBAL, Kind.RETURN)]
    b.blocks[b.current].statements += kept
    b.terminate(Return())
    check_all_bounds(b)
    if b.unwind is not None:
        left = kept if prog.bundle.several and starts(func.name) else drops
        b.blocks[b.unwind] = BasicBlock(list(left), Resume())
    finalized = frozenset(name for name in prog.classes if b.finalizing and f"{name}.__del__" in prog.funcs)
    return Body(func.name, b.locals, len(func.params), b.blocks, span_of(node), b.asides, finalized)


def stay_open(b: BodyBuilder, where: Span) -> None:
    resumed = b.func.asynchronous or b.func.name in b.prog.thrown_into()
    with b.landing_at(len(b.landings) if resumed else 0):
        b.assert_holds(Fits("Open", ()), "open", "generator ignored GeneratorExit", where, "GeneratorExit")


def run_call(b: BodyBuilder, e: ast.expr) -> None:
    done = b.prog.rewrites[e].call if e in b.prog.rewrites else e
    if isinstance(done, ast.IfExp):
        branches(b, done, lambda branch: run_call(b, branch))
        return
    assert isinstance(done, ast.Call)
    call_expr(b, done, None)


def stmt_Expr(b: BodyBuilder, s: ast.Expr) -> None:
    if isinstance(s.value, ast.Yield):
        assert s.value.value is not None
        value = value_of(b, s.value.value)
        end_statement(b, s)
        stay_open(b, span_of(s))
        target = b.new_block()
        b.terminate(Yield(value, target, span_of(s), b.cleanup(), s in b.delegated))
        b.current = target
        return
    t = b.prog.types[s.value]
    if s.value in b.prog.entered and s.value not in b.prog.rewrites:
        place_of(b, s.value)
    elif s.value in b.prog.lookups:
        address(b, s.value)
    elif t == NONE and isinstance(s.value, ast.Call):
        run_call(b, s.value)
    elif isinstance(s.value, ast.Call | ast.Await):
        temp_place(b, s.value)
    else:
        operand_of(b, s.value)
    end_statement(b, s)
    if isinstance(t, NeverT):
        b.dead_end()


def stmt_If(b: BodyBuilder, s: ast.If) -> None:
    if always(b, s.test):
        end_statement(b, s)
        build_block(b, s.body)
        return
    split(b, s, lambda: build_block(b, s.body), lambda: build_block(b, s.orelse))


def always(b: BodyBuilder, e: ast.expr) -> bool:
    if isinstance(e, ast.BoolOp):
        return isinstance(e.op, ast.And) and all(always(b, part) for part in e.values)
    target = b.prog.calls.get(e) if isinstance(e, ast.Call) else None
    tested = isinstance(target, InstanceOf) and target.always and not target.optional
    return tested or true_constant(rewritten.call if (rewritten := b.prog.rewrites.get(e)) else e)


def stmt_Assert(b: BodyBuilder, s: ast.Assert) -> None:
    if s.msg is None and not binds_late(s.test):
        b.assert_that(condition(b, s), assertion_text(s), span_of(s))
        return
    split(b, s, lambda: None, lambda: fail(b, s))


def assertion_text(s: ast.Assert) -> str:
    return f"assertion failed: {source_text(s.test)}"


def fail(b: BodyBuilder, s: ast.Assert) -> None:
    if s.msg is None:
        b.assert_that(Constant(False, BOOL), assertion_text(s), span_of(s))
    else:
        b.emit_call(Raise("AssertionError"), [operand_of(b, s.msg)], None, None, span_of(s))
        end_statement(b, s)
    b.dead_end()


def give_none(b: BodyBuilder, e: ast.expr) -> None:
    if isinstance(e, ast.IfExp):
        branches(b, e, lambda branch: give_none(b, branch))
    elif isinstance(e, ast.Call):
        call_expr(b, e, None)
    elif e in b.prog.rewrites:
        give_none(b, b.prog.rewrites[e].call)
    elif isinstance(e, ast.Await) and diverges(b.prog.types[e]):
        expression(b, e, Place(b.temp(NONE, e)))
    elif isinstance(e, ast.Await):
        temp_place(b, e)


def returned_value(b: BodyBuilder, s: ast.Return) -> None:
    if b.func.returned == NONE:
        if s.value is not None:
            give_none(b, s.value)
    elif s.value is not None and diverges(b.prog.types[s.value]):
        give_none(b, s.value)
    elif s.value in b.prog.nothing:
        give_none(b, s.value)
        write_none(b, s.value, Place(0), b.func.returned, span_of(s))
    elif s.value is not None and b.func.lends:
        borrow(b, s.value, Place(0), span_of(s.value))
    elif s.value is not None:
        b.overwrite(Place(0), value_of(b, s.value), b.func.returned, span_of(s))
    end_statement(b, s)


def leave_function(b: BodyBuilder) -> None:
    outer, b.returning = b.returning, True
    leave_scopes(b, 0)
    b.returning = outer


def stmt_Return(b: BodyBuilder, s: ast.Return) -> None:
    if b.func.owner is not None and b.func.node.name == "__init__":
        leave_function(b)
        with b.landing_at(0):
            returned_value(b, s)
    else:
        returned_value(b, s)
        if b.func.returned != NONE and s.value is not None and diverges(b.prog.types[s.value]):
            b.dead_end()
            return
        leave_function(b)
    b.returns.append(b.current)
    b.current = b.new_block()


def stmt_Pass(b: BodyBuilder, s: ast.Pass | NestedDef) -> None:
    pass


STATEMENTS: dict[type[ast.stmt], Callable[..., None]] = {
    ast.AnnAssign: stmt_Assign,
    ast.Assert: stmt_Assert,
    ast.Assign: stmt_Assign,
    ast.AugAssign: stmt_AugAssign,
    ast.Break: stmt_Break,
    ast.Continue: stmt_Continue,
    ast.Delete: stmt_Delete,
    ast.Expr: stmt_Expr,
    ast.For: stmt_For,
    ast.If: stmt_If,
    ast.Pass: stmt_Pass,
    ast.Raise: stmt_Raise,
    ast.Return: stmt_Return,
    ast.Try: stmt_Try,
    ast.While: stmt_While,
    Collect: stmt_Collect,
    NestedDef: stmt_Pass,
    Steps: stmt_Steps,
}
EXPRESSIONS: dict[type[ast.expr], Callable[..., None]] = {
    ast.Attribute: into_Attribute,
    ast.Await: into_Await,
    ast.BinOp: into_BinOp,
    ast.BoolOp: into_BoolOp,
    ast.Call: into_Call,
    ast.Compare: into_Compare,
    ast.Constant: into_Constant,
    ast.Dict: into_Dict,
    ast.DictComp: into_ListComp,
    ast.GeneratorExp: into_ListComp,
    ast.IfExp: into_IfExp,
    ast.JoinedStr: into_JoinedStr,
    ast.List: into_List,
    ast.ListComp: into_ListComp,
    ast.Name: into_Name,
    ast.NamedExpr: into_NamedExpr,
    ast.Set: into_Set,
    ast.SetComp: into_ListComp,
    ast.Subscript: into_Subscript,
    ast.Tuple: into_List,
    ast.UnaryOp: into_UnaryOp,
    FunctionValue: into_FunctionValue,
}


def statement(b: BodyBuilder, s: ast.stmt) -> None:
    STATEMENTS[type(s)](b, s)


def expression(b: BodyBuilder, e: ast.expr, dest: Place) -> None:
    EXPRESSIONS[type(e)](b, e, dest)


ENTRIES = Entries(statement, expression, assign_value, give_none)


def build(prog: Program, broken: set[ast.AST]) -> list[Body]:
    return [build_body(prog, func) for func in prog.funcs.values() if func.node not in broken]

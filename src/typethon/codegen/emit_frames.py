from dataclasses import replace

from typethon.codegen import async_generators, coroutines, generators
from typethon.codegen.c_names import c_function, ctype, mangle
from typethon.codegen.emit_func import FuncEmitter, Literals, turns
from typethon.codegen.error_codes import raised_test
from typethon.codegen.generators import DONE, RETURNED, drop_function, resume_function, resume_prototype
from typethon.codegen.values import zero
from typethon.middle.callables import called_future
from typethon.middle.intrinsic import Intrinsic
from typethon.middle.library import Libraries
from typethon.middle.program import Program
from typethon.middle.types import NONE, AsyncIterT, CoroT, DynT, IterT, Kind, OptT, Type, UnionT
from typethon.mir.body import (
    Aggregate,
    Assign,
    Await,
    BinaryOp,
    Body,
    Call,
    ClassTest,
    Drop,
    Fits,
    Keep,
    Len,
    Place,
    Ref,
    Resume,
    Return,
    Statement,
    Terminator,
    UnaryOp,
    Use,
    Yield,
    borrow_of,
    nodes,
    successors,
    uses_of,
)
from typethon.mir.dataflow import Liveness, solve
from typethon.syntax.flow import cleans_up


def started_apart(t: Type) -> bool:
    return isinstance(t, CoroT) and not t.builtin and not t.boxed


def kept_in_frame(body: Body) -> set[int]:
    every = set(range(len(body.locals)))
    live = solve(body, Liveness(every, every))
    owning = {i for i, d in enumerate(body.locals) if d.owns_heap and not started_apart(d.ty)}
    kept = set(range(body.arg_count + 1)) | owning
    for node in nodes(body):
        borrowed = node.place if isinstance(node, Keep) else getattr(borrow_of(node), "place", None)
        kept |= set() if borrowed is None else {borrowed.local}
        kept |= {node.flag} if isinstance(node, Drop) and node.flag is not None else set()
        if isinstance(node, Yield | Await):
            kept |= {*uses_of(node), *(i for b in successors(node) for i in live[b])}
    return {i for i in kept if body.locals[i].kind is not Kind.ABSENT}


def view_made(node: Statement | Terminator) -> tuple[Place, OptT | DynT | UnionT, Place] | None:
    made = node.rvalue if isinstance(node, Assign) else None
    if not isinstance(node, Assign) or not isinstance(made, Ref) or not isinstance(made.view, OptT | DynT | UnionT):
        return None
    return node.place, made.view, made.place


def views_lent(body: Body) -> dict[int, Type]:
    lent = [made for made in map(view_made, nodes(body)) if made is not None]
    return {dest.local: view for dest, view, _ in lent if body.locals[dest.local].kind is not Kind.ABSENT}


class FrameEmitter(FuncEmitter):
    closing = "closing"
    named = "generator"
    ending: tuple[str, ...] = ("StopIteration",)

    def __init__(self, prog: Program, body: Body, literals: Literals, libraries: Libraries) -> None:
        super().__init__(prog, body, literals, libraries)
        func = prog.funcs[body.name]
        assert isinstance(func.ret, IterT | CoroT)
        self.frame = func.ret
        self.heap = type(func.ret) is IterT and func.recursive
        self.kept = kept_in_frame(body)
        self.views = views_lent(body)

    def slot(self, local: int) -> str:
        if self.heap and local == 0:
            return "g->_0"
        return f"{generators.locals_of(self.heap)}{local}" if local in self.kept else super().slot(local)

    def held(self, framed: bool) -> list[str]:
        first = int(self.heap) if framed else 1
        return [
            self.declared(i)
            for i, d in enumerate(self.body.locals)
            if i >= first and (i in self.kept) is framed and d.ty != NONE and d.kind is not Kind.GLOBAL
        ]

    def passing(self) -> list[str]:
        return [*turns(self.body), *(f"    {declared};" for declared in self.held(framed=False))]

    def rvalue(self, rv: Use | BinaryOp | UnaryOp | Aggregate | Len | ClassTest | Fits) -> str:
        return f"!{self.closing}" if isinstance(rv, Fits) and rv.op == "Open" else super().rvalue(rv)

    def frame_name(self) -> str:
        return ctype(self.frame)

    def creation_prototype(self) -> str:
        return f"static {self.frame_name()} {c_function(self.body.name)}({self.params()})"

    def creation(self) -> str:
        if self.heap and isinstance(self.frame, IterT):
            return generators.boxed_creation(self.frame, self.creation_prototype(), self.body.arg_count)
        return coroutines.creation(self.frame_name(), self.creation_prototype(), self.body.arg_count)

    def owned(self) -> list[tuple[int, Type]]:
        return [(i, d.ty) for i, d in enumerate(self.body.locals[1 : self.body.arg_count + 1], 1) if d.owns_heap]

    def frame_fields(self) -> list[str]:
        return [*self.held(framed=True), *(f"{ctype(view)} v{local}" for local, view in self.views.items())]

    def statement(self, stmt: Statement) -> None:
        lent = view_made(stmt)
        if lent is None or self.is_absent(stmt):
            super().statement(stmt)
            return
        dest, view, source = lent
        slot = f"{generators.locals_of(self.heap)[:-1]}v{dest.local}"
        self.emit(f"{slot} = {self.viewed_ref(view, *self.place(source)).removeprefix('&')};")
        self.emit(f"{self.place(dest)[0]} = &{slot};")

    def struct(self) -> str:
        if self.heap and isinstance(self.frame, IterT):
            return generators.frame_def(self.frame, self.frame_fields())
        return coroutines.struct_def(self.frame_name(), self.frame_fields())

    def iteration_raised(self) -> str:
        tests = [(e, raised_test(self.prog, (e,))) for e in self.ending]
        return " else ".join(f'if ({test}) tt_iteration_raised("{self.named} raised {e}");' for e, test in tests)


class GeneratorEmitter(FrameEmitter):
    @property
    def iterator(self) -> IterT:
        assert isinstance(self.frame, IterT)
        return self.frame

    def declarations(self) -> list[str]:
        t = self.iterator
        return [
            f"{self.creation_prototype()};",
            f"{resume_prototype(t)};",
            f"static void tt_drop_{mangle(t)}({ctype(t)} *g);",
        ]

    def run(self) -> str:
        t = self.iterator
        body = [*self.passing(), *generators.dispatch(self.body, t), *self.blocks()]
        return "\n".join(
            [self.creation(), f"{resume_prototype(t)} {{", *body, "}", drop_function(t, self.owned(), self.heap)]
        )

    def finished(self, state: int) -> str:
        return f"{generators.release(self.heap)}g->state = {state}; return {zero(self.iterator.item)};"

    def terminator(self, term: Terminator) -> None:
        if isinstance(term, Yield):
            k = generators.yield_state(self.body, term)
            self.emit(f"TT_PARK(g) g->state = {k}; return {self.operand(term.value)};")
        elif isinstance(term, Return):
            self.emit(self.finished(DONE if self.iterator.result == NONE else RETURNED))
        elif isinstance(term, Resume):
            self.emit(self.iteration_raised())
            self.emit(self.finished(DONE))
        else:
            super().terminator(term)

    def call(self, term: Call) -> None:
        if term.callee is not Intrinsic.DELEGATED:
            super().call(term)
            return
        (source,) = term.args
        given = self.operand_type(source)
        assert isinstance(given, IterT) and term.destination is not None
        shut = f"{self.place(term.destination)[0]} = {resume_function(given)}({self.operand(source)}, 1)"
        self.emit(f"if (given == 1) {{ tt_suspended kept = tt_close_begin(); {shut}; tt_close_given(kept); }} else")
        super().call(term)
        self.emit("given = 0;")


class CoroutineEmitter(FrameEmitter):
    named = "coroutine"

    @property
    def coroutine(self) -> CoroT:
        assert isinstance(self.frame, CoroT)
        return self.frame

    @property
    def result(self) -> Type:
        return NONE if self.prog.funcs[self.body.name].lends else self.body.ret

    def declarations(self) -> list[str]:
        return [f"{self.creation_prototype()};", *coroutines.declarations(self.coroutine, self.result)]

    def leaf(self, a: Await) -> bool:
        f = self.place(a.future)[1]
        return isinstance(f, CoroT) and f.builtin and not f.framed

    def leaves(self) -> dict[int, str]:
        return {b: self.site(a) for b, a in coroutines.suspensions(self.body) if self.leaf(a) and a.timeout is None}

    def await_state(self, term: Await) -> int:
        return [a for _, a in coroutines.suspensions(self.body)].index(term) + 1

    def run(self) -> str:
        t, result = self.coroutine, self.result
        dispatch = coroutines.dispatch(self.body, self.leaves())
        step = [f"{coroutines.step_prototype(t)} {{", *self.passing(), *dispatch, *self.blocks(), "}"]
        drops = coroutines.drop_function(t, self.owned(), result)
        return "\n".join([self.creation(), *step, coroutines.poll_function(t), drops, *coroutines.glue(t, result)])

    def emit_leaving(self, term: Await, text: str) -> None:
        leave = f"goto bb{term.unwind};"
        self.emit(text.replace(leave, self.site(term) + leave))

    def awaiting(self, term: Await) -> None:
        k = self.await_state(term)
        fut, t = self.place(term.future)
        assert isinstance(t, CoroT)
        pointer = fut if t.boxed else f"&{fut}"
        limit = None if term.timeout is None else f"&{self.place(term.timeout)[0]}"
        leaf = self.leaf(term)
        if leaf or limit is not None:
            self.emit_leaving(term, coroutines.undriven(term))
        if limit is not None:
            entry = coroutines.limit_entry(term, k, limit, t, "&" + fut)
            self.emit_leaving(term, coroutines.limited(term, limit, entry, leaf))
        polled = f"tt_poll_{mangle(coroutines.unboxed(t))}({pointer}, task)"
        if limit is not None:
            polled = coroutines.polled_apart(limit, polled)
        self.emit(f"if (!{polled}) {{ TT_PARK(g) g->state = {k}; return false; }}")
        if limit is not None:
            self.emit(coroutines.limit_raised(term, limit))
        self.emit_leaving(term, f"if (tt_unwinding) {{ goto bb{term.unwind}; }}")
        for line in self.awaited(term, t, fut, pointer):
            self.emit_leaving(term, line)
        self.emit(f"goto bb{term.target};")

    def awaited(self, term: Await, t: CoroT, fut: str, pointer: str) -> list[str]:
        if t.func == "$future_anext":
            dest = None if term.destination is None else self.place(term.destination)[0]
            source = t.parts[0]
            assert isinstance(source, AsyncIterT)
            return async_generators.taken_item(source, fut, dest)
        if term.destination is None:
            return [] if t.builtin else [f"({pointer})->state = {coroutines.TAKEN};"]
        dest, result = self.place(term.destination)
        held = called_future(t) is not None
        if held or not t.builtin:
            value = coroutines.result_of(fut, result) if held else f"({pointer})->_0"
            state = f"*(int32_t *){fut}->frame" if held else f"({pointer})->state"
            return [f"{dest} = {value};", f"{state} = {coroutines.TAKEN};"]
        if t.func == "$future_join":
            return coroutines.taken_join(dest, fut, result, term.unwind)
        if t.func == "$future_gather_list":
            return coroutines.taken_gather_list(dest, fut, result, term.unwind)
        lone = [f"{dest} = tt_taken_{t.native}(&{fut});"]
        return coroutines.taken_gather(dest, fut, result, t.parts, term.unwind) if t.parts else lone

    def terminator(self, term: Terminator) -> None:
        if isinstance(term, Await):
            self.awaiting(term)
        elif isinstance(term, Return):
            self.emit(f"g->state = {coroutines.DONE}; return true;")
        elif isinstance(term, Resume):
            self.emit(self.iteration_raised())
            self.emit(f"g->state = {coroutines.FAILED}; return true;")
        else:
            super().terminator(term)


class AsyncGeneratorEmitter(CoroutineEmitter):
    closing = "g->closing"
    named = "async generator"
    ending = ("StopIteration", "StopAsyncIteration")

    @property
    def iterator(self) -> AsyncIterT:
        assert isinstance(self.frame, AsyncIterT)
        return self.frame

    def frame_name(self) -> str:
        return async_generators.frame_type(self.iterator)

    def frame_fields(self) -> list[str]:
        return [f"{ctype(self.iterator.item)} item", "bool closing", *super().frame_fields()]

    def declarations(self) -> list[str]:
        return [f"{self.creation_prototype()};", *async_generators.declarations(self.iterator)]

    def await_state(self, term: Await) -> int:
        return async_generators.await_state(self.body, term)

    def run(self) -> str:
        t = self.iterator
        func = self.prog.funcs[self.body.name]
        later = cleans_up(func.node)
        yields = len(generators.suspensions(self.body))
        step = [
            f"{async_generators.step_prototype(t)} {{",
            *self.passing(),
            *async_generators.dispatch(self.body, self.leaves()),
            *self.blocks(),
            "}",
        ]
        owned = self.owned()
        return "\n".join(
            [
                self.creation(),
                *step,
                async_generators.erased_step(t),
                async_generators.dispose_function(t, owned),
                async_generators.drop_function(t, later, yields),
                async_generators.box_function(t),
                async_generators.anext_function(t),
                async_generators.aclose_function(t, owned, yields),
            ]
        )

    def terminator(self, term: Terminator) -> None:
        if isinstance(term, Yield):
            k = generators.yield_state(self.body, term)
            self.emit(f"g->item = {self.operand(term.value)}; TT_PARK(g) g->state = {k}; return true;")
        else:
            super().terminator(term)


def emitter(prog: Program, body: Body, literals: Literals, libraries: Libraries) -> FuncEmitter:
    func = prog.funcs.get(body.name)
    if func is not None and isinstance(func.ret, AsyncIterT):
        return AsyncGeneratorEmitter(prog, body, literals, libraries)
    if func is not None and func.coroutine:
        return CoroutineEmitter(prog, body, literals, libraries)
    generator = func is not None and func.generator
    return (GeneratorEmitter if generator else FuncEmitter)(prog, body, literals, libraries)


def heap_iterators(order: list[FrameEmitter]) -> list[IterT]:
    return [e.frame for e in order if e.heap and isinstance(e.frame, IterT)]


def frame_structs(emitters: list[FrameEmitter]) -> list[str]:
    by_type: dict[Type, FrameEmitter] = {e.frame: e for e in emitters}
    order: list[FrameEmitter] = []

    def visit(e: FrameEmitter) -> None:
        if e in order:
            return
        for decl in (e.body.locals[i] for i in sorted(e.kept)):
            held = by_type.get(decl.ty) if decl.ref is None else None
            if held is not None and not held.heap and not isinstance(decl.ty, AsyncIterT):
                visit(held)
        order.append(e)

    for e in emitters:
        visit(e)
    typedefs = [f"typedef struct {e.frame_name()} {e.frame_name()};" for e in order]
    boxes = [
        f"typedef {ctype(e.frame)} *{ctype(replace(e.frame, boxed=True))};" for e in order if isinstance(e.frame, CoroT)
    ]
    pointers = [f"typedef {e.frame_name()} *{ctype(e.frame)};" for e in order if isinstance(e.frame, AsyncIterT)]
    held = heap_iterators(order)
    frames = [f"typedef struct {generators.frame_type(t)} {generators.frame_type(t)};" for t in held]
    handles = [generators.handle_def(t) for t in held]
    return typedefs + boxes + pointers + frames + handles + [e.struct() for e in order]

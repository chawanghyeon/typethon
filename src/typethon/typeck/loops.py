import ast
from dataclasses import dataclass

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, error_at, help_only
from typethon.middle.program import CallTarget, DictView, FnDef, ForLoop, Intrinsic, LoopKind, RefMode, Taken, Taking
from typethon.middle.types import (
    INT,
    NONE,
    TEXTS,
    AsyncIterT,
    DictT,
    EnumT,
    IterT,
    Kind,
    ListT,
    Mode,
    OptT,
    SetT,
    TupleT,
    Type,
    immutable,
    item_type,
    shared_copy,
    shares,
    show,
)
from typethon.syntax.astutil import call_args, calls_builtin, is_constant, method_call
from typethon.syntax.walk import walk
from typethon.typeck.collect import (
    Collector,
)
from typethon.typeck.methods import DICT_VIEWS

GATHERED_INTO = {Taking.LISTS: ListT, Taking.DICTS: DictT, Taking.REST: ListT}
PARTS = (LoopKind.ELEMENTS, LoopKind.VIEW, LoopKind.STR, LoopKind.RANGE, LoopKind.ITERATOR)
PARTS_TAKEN = "a list, a `tuple[T, ...]`, a set, a dict, a dict view, a str, `range(...)` or an iterator"


@dataclass(frozen=True)
class Unpacked:
    how: LoopKind
    kinds: list[Kind]
    elems: list[Type]
    parts: tuple[ForLoop, ...] = ()
    strict: bool = False


def taken_items(by: Taken, item: Type) -> CompileError:
    if by.how in GATHERED_INTO:
        return shared_copy(GATHERED_INTO[by.how], item, by.at, f"`{by.text}`")
    return error_at(
        by.at,
        Code.SHARED_REFERENCE,
        f"`{by.text}` hands out the {show(item)} objects that `{by.source}` still holds in CPython; "
        f"loop over `{by.source}` and take `copy.deepcopy` of the item",
    )


def iterator_of(it: ast.expr) -> ast.expr:
    return vars(it).get("iterated_by", it)


class Loops(Collector):
    types: dict[ast.expr, Type]
    uses: dict[ast.expr, Mode]
    for_loops: dict[ast.For, ForLoop]
    pinned: set[ast.expr]
    prechecked: set[ast.expr]
    calls: dict[ast.Call, CallTarget]

    def stmt_For(self, s: ast.For) -> None:
        try:
            self.heading(s)
            keyed = True
        except CompileError as e:
            self.recover(e)
            self.poison(s.target)
            keyed = False
        if keyed:
            self.keyed_loop(s)
        else:
            self.loop(s.body)
        self.block(s.orelse)

    def heading(self, s: ast.For) -> None:
        if isinstance(s.target, ast.Tuple):
            self.tuple_loop(s, s.target)
        elif isinstance(s.target, ast.Name):
            kind, elem = self.loop_element(s)
            self.loop_var(s.target, kind, elem)
        else:
            raise error_at(s.target, Code.INVALID_LOOP, "a for loop needs a loop variable or a tuple of them")

    def loop_var(self, target: ast.expr, kind: Kind, elem: Type) -> None:
        if not isinstance(target, ast.Name):
            raise error_at(target, Code.INVALID_LOOP, "a loop unpacks into plain variables")
        by = self.taken.get(target.id)
        lent = target.id in self.lenders
        if by is not None and by.how is not Taking.READS and kind is Kind.LOOP and shares(elem) and not lent:
            raise taken_items(by, elem)
        func, var = self.variable(target)
        if var is None:
            self.declare(func, target, kind, elem)
        elif var.kind != kind or var.type != elem:
            known = f"`{target.id}` is already a {var.kind.value} of type {show(var.type)}"
            raise error_at(target, Code.NAME_CONFLICT, f"{known}", help_only("give this loop another variable name"))
        self.types[target] = elem

    def tuple_loop(self, s: ast.For, target: ast.Tuple) -> None:
        it, backward = self.loop_source(s)
        unpacked = self.tuple_elements(it, self.rest_of(target))
        self.record(s, ForLoop(unpacked.how, iterator_of(it), backward, None, unpacked.parts, unpacked.strict))
        if len(unpacked.elems) != len(target.elts):
            raise error_at(
                target,
                Code.INVALID_LOOP,
                f"cannot unpack {len(unpacked.elems)} values into {len(target.elts)} names",
            )
        for name, kind, elem in zip(target.elts, unpacked.kinds, unpacked.elems, strict=True):
            self.loop_var(name, kind, elem)

    def keyed_loop(self, s: ast.For) -> None:
        keys = self.looping_keys(s)
        self.key_loops += [] if keys is None else [keys]
        self.loop(s.body)
        if keys is not None:
            self.key_loops.pop()

    def rest_of(self, target: ast.Tuple) -> Taken | None:
        last = target.elts[-1]
        by = self.taken.get(last.id) if isinstance(last, ast.Name) else None
        return by if by is not None and by.how is Taking.REST else None

    def tuple_elements(self, it: ast.expr, rest: Taken | None) -> Unpacked:
        view = self.dict_view(it)
        if view is not None and view[1].attr == "items":
            call, f = view
            t = self.expr(f.value, None, Mode.READ)
            if call.args or call.keywords:
                raise error_at(call, Code.INVALID_ARGUMENTS, "`items()` takes no arguments")
            assert isinstance(t, DictT)
            return Unpacked(LoopKind.ITEMS, [Kind.LOOP, Kind.LOOP], [t.key, t.value])
        if calls_builtin(it, "enumerate"):
            return self.enumerate_elements(it, rest)
        if calls_builtin(it, "zip"):
            return self.zip_elements(it)
        t = self.iterated_object(it)
        if isinstance(t, IterT) and not isinstance(t, AsyncIterT) and isinstance(t.item, TupleT):
            return Unpacked(LoopKind.ITERATOR, [Kind.LOCAL] * len(t.item.elems), list(t.item.elems))
        if not (isinstance(t, ListT | SetT) and isinstance(t.elem, TupleT)):
            raise error_at(
                it,
                Code.INVALID_LOOP,
                f"can only unpack a list or set of tuples, `items()` or `enumerate(...)`, got {show(t)}",
            )
        return Unpacked(LoopKind.ROWS, [Kind.LOOP] * len(t.elem.elems), list(t.elem.elems))

    def enumerate_elements(self, it: ast.Call, rest: Taken | None) -> Unpacked:
        args = call_args(it)
        if not 1 <= len(args) <= 2 or len(it.args) < 1 or any(kw.arg != "start" for kw in it.keywords):
            raise error_at(it, Code.INVALID_ARGUMENTS, "`enumerate` takes an iterable and an optional int start")
        part, kind, elem = self.part_of(args[0], "enumerate", rest)
        if len(args) == 2 and self.expr(args[1], INT, Mode.READ) != INT:
            raise error_at(args[1], Code.INVALID_ARGUMENT_TYPE, "the `enumerate` start must be an int")
        return Unpacked(LoopKind.ENUMERATE, [Kind.LOCAL, kind], [INT, elem], (part,))

    def zip_elements(self, it: ast.Call) -> Unpacked:
        flags = [
            kw.value
            for kw in it.keywords
            if kw.arg == "strict" and isinstance(kw.value, ast.Constant) and isinstance(kw.value.value, bool)
        ]
        if not it.args or len(flags) != len(it.keywords):
            raise error_at(it, Code.INVALID_ARGUMENTS, "`zip` takes iterables and an optional `strict=True` or `False`")
        found = [self.part_of(a, "zip") for a in it.args]
        parts = tuple(part for part, _, _ in found)
        strict = any(is_constant(f, True) for f in flags)
        return Unpacked(LoopKind.ZIP, [kind for _, kind, _ in found], [elem for _, _, elem in found], parts, strict)

    def part_of(self, it: ast.expr, what: str, rest: Taken | None = None) -> tuple[ForLoop, Kind, Type]:
        view = self.dict_view(it)
        if view is not None and view[1].attr == "items":
            raise error_at(it, Code.INVALID_ARGUMENT_TYPE, f"`{what}` does not take `items()`; loop over it directly")
        kind, elem, how, shown = self.loop_over(it, rest)
        if how not in PARTS:
            raise error_at(it, Code.INVALID_ARGUMENT_TYPE, f"`{what}` takes {PARTS_TAKEN}")
        source = view[1].value if view is not None and shown is not None else iterator_of(it)
        return ForLoop(how, source, False, shown), kind, elem

    def loop_source(self, s: ast.For) -> tuple[ast.expr, bool]:
        it = s.iter
        if calls_builtin(it, "reversed"):
            if len(it.args) != 1 or it.keywords:
                raise error_at(it, Code.INVALID_ARGUMENTS, "`reversed` takes one list, str or range(...)")
            return it.args[0], True
        return it, False

    def loop_element(self, s: ast.For) -> tuple[Kind, Type]:
        it, backward = self.loop_source(s)
        kind, elem, how, view = self.loop_over(it)
        if how is LoopKind.ELEMENTS and view is None and not backward and shares(elem) and self.fresh_list(it):
            kind, how = Kind.LOCAL, LoopKind.CONSUME
        elif how in (LoopKind.ELEMENTS, LoopKind.VIEW) and immutable(elem) and self.copies_each(s, elem):
            kind, how = Kind.LOCAL, LoopKind.COPIED
        self.record(s, ForLoop(how, iterator_of(it), backward, view))
        return kind, elem

    def copies_each(self, s: ast.For, elem: Type) -> bool:
        assert isinstance(s.target, ast.Name)
        func, var = self.variable(s.target)
        if var is not None and var.kind is Kind.LOCAL and var.type == elem:
            return True
        if self.module.modes.takes(func.name, self.bindings.key(s.target)):
            return True
        paused = self.current().coroutine and any(isinstance(n, ast.Await) for b in s.body for n in walk(b))
        return paused and type(self.types.get(s.iter)) is ListT

    def fresh_list(self, it: ast.expr) -> bool:
        if type(self.types.get(it)) is not ListT:
            return False
        if it in self.opened_reads:
            return True
        if isinstance(it, ast.List | ast.Tuple | ast.ListComp):
            return it not in self.comprehensions or self.comprehensions[it][0] not in self.lent_gathers
        callee = self.called_function(it)
        return callee is not None and callee.lends is RefMode.NEVER and not callee.viewing

    def record(self, s: ast.For, loop: ForLoop) -> None:
        listed = isinstance(self.types.get(loop.source), ListT) and loop.view is None
        if loop.backward and loop.kind not in (LoopKind.RANGE, LoopKind.STR) and not listed:
            raise error_at(s.iter, Code.INVALID_ARGUMENTS, "`reversed` takes a list, a str or range(...)")
        self.for_loops[s] = loop

    def counted_over(self, it: ast.expr) -> tuple[Kind, Type, LoopKind, DictView | None] | None:
        if isinstance(it, ast.Name) and it.id in self.enums:
            return Kind.LOCAL, EnumT(it.id), LoopKind.MEMBERS, None
        if not calls_builtin(it, "range"):
            return None
        if not 1 <= len(it.args) <= 3 or it.keywords:
            raise error_at(it, Code.INVALID_ARGUMENTS, "range takes one to three int arguments")
        for a in it.args:
            if self.expr(a, INT, Mode.READ) != INT:
                raise error_at(a, Code.INVALID_ARGUMENT_TYPE, "range arguments must be int")
        return Kind.LOCAL, INT, LoopKind.RANGE, None

    def loop_over(self, it: ast.expr, rest: Taken | None = None) -> tuple[Kind, Type, LoopKind, DictView | None]:
        counted = self.counted_over(it)
        if counted is not None:
            return counted
        view = self.dict_view(it)
        if view is not None and view[1].attr in DICT_VIEWS:
            return self.dict_view_loop(*view)
        if isinstance(it, ast.Tuple):
            t = self.list_literal(it, None)
            self.types[it] = t
            self.uses[it] = Mode.READ
            assert isinstance(t, ListT)
            return Kind.LOOP, t.elem, LoopKind.ELEMENTS, None
        return self.element_loop(it, self.iterated_object(it), rest)

    def iterated_object(self, it: ast.expr) -> Type:
        vars(it).pop("iterated_by", None)
        held = self.held_items(it)
        if held is not it:
            vars(it)["iterated_by"] = held
            return self.iterated(held)
        t = self.iterated(it)
        if self.method_of(t, "__iter__") is None:
            return t
        call, made = self.operator_call(it, "__iter__", it, [], t)
        target = self.calls[call]
        assert isinstance(target, FnDef)
        self.check_aside(self.funcs[target.name])
        if not isinstance(made, IterT):
            raise error_at(
                it,
                Code.INVALID_LOOP,
                f"`__iter__` of {show(t)} gives {show(made)}, and a loop needs an `Iterator[...]` from it",
            )
        vars(it)["iterated_by"] = call
        return made

    def element_loop(
        self, it: ast.expr, t: Type, rest: Taken | None = None
    ) -> tuple[Kind, Type, LoopKind, DictView | None]:
        if isinstance(t, AsyncIterT):
            raise error_at(
                it,
                Code.INVALID_LOOP,
                "an async generator is looped over with `async for`",
                help_only("write `async for` in an `async def`"),
            )
        if isinstance(t, IterT):
            return Kind.LOCAL, t.item, LoopKind.ITERATOR, None
        if isinstance(t, DictT):
            return Kind.LOOP, t.key, LoopKind.VIEW, DictView.KEYS
        if t in TEXTS:
            return Kind.LOCAL, item_type(t) or t, LoopKind.STR, None
        if isinstance(t, ListT | SetT):
            return Kind.LOOP, t.elem, LoopKind.ELEMENTS, None
        if rest is not None:
            raise error_at(
                rest.at,
                Code.INVALID_ASSIGNMENT,
                f"`{rest.text}` takes the rest of a list, a `tuple[T, ...]` or a str, "
                f"and a {show(t)} has a type for each of its items",
                help_only(f"index the items, like `{rest.source}[0]`, or hold them in a list"),
            )
        raise error_at(
            it,
            Code.INVALID_LOOP,
            f"can only loop over a list, a set, a str, a bytes, range(...) or an iterator, got {show(t)}",
        )

    def iterated(self, it: ast.expr) -> Type:
        if it in self.prechecked:
            return self.types[it]
        self.pinned.add(it)
        t = self.expr(it, None, Mode.READ)
        if isinstance(t, IterT):
            self.uses[it] = Mode.INOUT if isinstance(it, ast.Name) else Mode.OWN
        return t

    def next_item(self, e: ast.Call) -> Type:
        if e.keywords or not 1 <= len(e.args) <= 2:
            raise error_at(e, Code.INVALID_ARGUMENTS, "`next` takes an iterator and an optional default")
        source = e.args[0]
        t = self.iterated(source)
        if not isinstance(t, IterT) or isinstance(t, AsyncIterT):
            raise error_at(source, Code.INVALID_ARGUMENT_TYPE, f"`next` takes an iterator, got {show(t)}")
        self.calls[e] = Intrinsic.NEXT
        if len(e.args) == 1:
            return t.item
        default = e.args[1]
        if self.given_none(default):
            return t.item if isinstance(t.item, OptT) else OptT(t.item)
        if self.expr(default, t.item, Mode.OWN) != t.item:
            raise error_at(default, Code.INVALID_ARGUMENT_TYPE, f"the default of `next` must be {show(t.item)} or None")
        return t.item

    def throw_item(self, e: ast.Call) -> Type:
        source, caught = e.args
        if not isinstance(self.iterated(source), IterT):
            raise error_at(source, Code.INVALID_ARGUMENT_TYPE, "a `with` resumes the generator it made")
        self.read_caught(caught)
        self.calls[e] = Intrinsic.THROW
        return NONE

    def dict_view(self, it: ast.expr) -> tuple[ast.Call, ast.Attribute] | None:
        view = method_call(it)
        if view is None or view[1].attr not in (*DICT_VIEWS, "items"):
            return None
        view[1].value = self.held_by_library(view[1].value)
        return view if isinstance(self.base_type(view[1].value), DictT) else None

    def dict_view_loop(self, it: ast.Call, f: ast.Attribute) -> tuple[Kind, Type, LoopKind, DictView]:
        if it.args or it.keywords:
            raise error_at(it, Code.INVALID_ARGUMENTS, f"`{f.attr}` takes no arguments")
        t = self.expr(f.value, None, Mode.READ)
        assert isinstance(t, DictT)
        return Kind.LOOP, t.key if f.attr == "keys" else t.value, LoopKind.VIEW, DICT_VIEWS[f.attr]

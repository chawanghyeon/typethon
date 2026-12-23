import ast
from typing import cast

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Applicability, CompileError, Fix, error_at, help_only, replaced
from typethon.middle.program import (
    INIT,
    Destructure,
    Func,
    FunctionValue,
    Keyed,
    Once,
    RefMode,
    Rewrite,
    Twins,
    Var,
)
from typethon.middle.special import BINARY
from typethon.middle.types import (
    BOOL,
    CATCH_ALL,
    EXCEPTION,
    EXCEPTIONS,
    FALSE,
    INFERRED,
    INT,
    KEY_KINDS,
    NONE,
    STR,
    AsyncIterT,
    ClassT,
    DictT,
    DynT,
    IterT,
    Kind,
    ListT,
    Mode,
    OptT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    ancestors,
    hashable,
    holds_views,
    immutable,
    is_copy,
    members_of,
    present,
    shared_items,
    show,
    wrapped_by,
)
from typethon.syntax.astutil import (
    READ_BACK,
    access_path,
    all_leaves,
    assigned_target,
    bool_literal,
    impure,
    is_none,
    is_place,
    may_fall_off,
    method_call,
    own_nodes,
    placed,
    plain_names,
    read_names,
    same_expression,
    side_by_side,
    source_text,
)
from typethon.syntax.walk import copied, walk
from typethon.typeck.choices import Again
from typethon.typeck.collect import (
    float_fix,
    merged_literals,
    mismatch,
    unassignable,
)
from typethon.typeck.context import CheckContext
from typethon.typeck.narrow import common
from typethon.validate.markers import SETTER
from typethon.validate.syntax import caught, index_names, raised, stored_roots

UNPACK = help_only("unpack it into a variable of its own, or store `copy.deepcopy` of each item")
DELETABLE = (Kind.LOCAL, Kind.READ, Kind.OWN)


def require_assignable(node: ast.AST, t: Type, place: Type) -> None:
    if t != place:
        raise unassignable(node, t, place, "a place")


def returns_nothing(func: Func, s: ast.Return) -> CompileError:
    return error_at(s, Code.INVALID_RETURN_TYPE, f"`{func.name}` returns None and cannot return a value")


def is_field_path(e: ast.expr) -> bool:
    return isinstance(e, ast.Attribute) and all(isinstance(p, ast.Attribute | ast.Name) for p in access_path(e))


class Statements(CheckContext):
    wraps: dict[ast.expr, OptT | UnionT]

    def stmt(self, s: ast.stmt) -> None:
        handler = getattr(self, f"stmt_{type(s).__name__}", None)
        if handler is None:
            raise error_at(s, Code.UNSUPPORTED_SYNTAX, f"unsupported statement `{type(s).__name__}`")
        outer, self.initializing = self.initializing, self.builds_value(s)
        handler(s)
        self.initializing = outer
        if isinstance(s, ast.Assign | ast.AnnAssign):
            self.kill_assigned([s])
        if isinstance(s, ast.Assign):
            self.narrow_stored(s, vars(s).get(READ_BACK))

    def builds_value(self, s: ast.stmt) -> bool:
        func = self.current()
        if func.name != INIT or not isinstance(s, ast.Assign | ast.AnnAssign):
            return False
        target = assigned_target(s)
        return isinstance(target, ast.Name) and target.id in self.module.values and s in func.node.body

    def stmt_Assign(self, s: ast.Assign) -> None:
        if isinstance(s.targets[0], ast.Tuple) and self.is_swap(s):
            self.swap(s)
            return
        if isinstance(s.targets[0], ast.Tuple):
            self.unpack(s, s.targets[0])
            return
        if self.set_property(s.targets[0], s.value):
            return
        self.assign(s.targets[0], s.value, None)
        chain = self.chained.get(s.targets[0].id) if isinstance(s.targets[0], ast.Name) else None
        if chain is not None and not immutable(self.types[s.value]):
            text, shared = source_text(chain), show(self.types[s.value])
            raise error_at(
                chain,
                Code.SHARED_REFERENCE,
                f"`{text}` makes every target one {shared} in CPython",
                help_only("assign each its own"),
            )

    def set_property(self, target: ast.expr, value: ast.expr) -> bool:
        if isinstance(target, ast.Subscript) and self.partial_kind(target.value, ast.Dict) is not None:
            return False
        base = self.owner_type(target)
        decl = self.typed_decl(base)
        if decl is not None and base is not None and isinstance(target, ast.Subscript):
            return self.typed_store(target, base, decl, value)
        if base is not None and self.item_change(target, base, "__setitem__", [value]):
            return True
        setter = None if base is None else self.property_setter(target, base)
        if base is None or setter is None or not isinstance(target, ast.Attribute):
            return False
        call = self.operator_call(target, setter, target.value, [value], base)[0]
        self.reflected.add(call)
        self.rewrites[target] = Rewrite(call)
        return True

    def property_setter(self, target: ast.expr, base: Type) -> str | None:
        if not isinstance(target, ast.Attribute) or self.method_of(base, SETTER + target.attr) is None:
            return None
        settable = self.getter(target, base) is not None or self.validated_field(target, base)
        return SETTER + target.attr if settable else None

    def validated_field(self, target: ast.Attribute, base: Type) -> bool:
        if not isinstance(base, ClassT | DynT) or target.attr not in self.classes[base.name].fields:
            return False
        return not self.current().node.name.startswith(("__init__", SETTER, "model_with_", "model_updated"))

    def item_change(self, target: ast.expr, base: Type, name: str, values: list[ast.expr]) -> bool:
        if not isinstance(target, ast.Subscript) or self.method_of(base, name) is None:
            return False
        if isinstance(target.slice, ast.Slice):
            raise error_at(target, Code.INVALID_INDEX, f"`{name}` takes one key, not a slice")
        self.set_through(target, base, name, [target.slice, *values], bool(values))
        return True

    def set_through(
        self, target: ast.Subscript, base: Type, name: str, given: list[ast.expr], reflected: bool = False
    ) -> None:
        call = self.operator_call(target, name, target.value, given, base)[0]
        self.reflected |= {call} if reflected else set()
        self.rewrites[target] = Rewrite(call)

    def is_swap(self, s: ast.Assign) -> bool:
        target, value = s.targets[0], s.value
        return (
            isinstance(target, ast.Tuple)
            and isinstance(value, ast.Tuple)
            and len(target.elts) == len(value.elts) == 2
            and all(self.is_variable_place(e) for e in target.elts)
            and same_expression(target.elts[0], value.elts[1])
            and same_expression(target.elts[1], value.elts[0])
            and not stored_roots(target.elts) & index_names(target.elts)
        )

    def splits(self, s: ast.Assign, target: ast.Tuple) -> bool:
        value = s.value
        if not isinstance(value, ast.Tuple) or s in self.unpacked or len(value.elts) != len(target.elts):
            return False
        names, read = plain_names(target.elts), read_names(value)
        if len(names) != len(target.elts) or len(set(names)) != len(names) or read & set(names):
            return False
        calm = all(isinstance(e, ast.Constant | ast.Name) or is_field_path(e) for e in value.elts[1:])
        return calm and any(map(self.lendable_part, all_leaves(value.elts)))

    def split_parts(self, s: ast.Assign, target: ast.Tuple) -> None:
        assert isinstance(s.value, ast.Tuple)
        for part, elem in zip(target.elts, s.value.elts, strict=True):
            self.assign(part, elem, None)
        self.types[s.value] = TupleT(tuple(self.types[part] for part in target.elts))
        self.uses[s.value] = Mode.OWN
        self.destructures[s] = Destructure.SPLIT

    def unpack(self, s: ast.Assign, target: ast.Tuple) -> None:
        if self.splits(s, target):
            self.split_parts(s, target)
            return
        func = self.current()
        known = [self.target_type(e) for e in target.elts]
        expected = TupleT(tuple(t for t in known if t is not None)) if None not in known else None
        if s in self.unpacked:
            self.base_calls.add(s.value)
        self.unpackable.add(s.value)
        t = self.expr(s.value, None if s in self.unpacked else expected, Mode.OWN)
        elems = self.unpacked_fields(s, t)
        if isinstance(t, VarTupleT):
            raise error_at(
                s,
                Code.INVALID_ASSIGNMENT,
                f"cannot unpack {show(t)} into {len(target.elts)} targets, as its length is known only when it runs",
                help_only("index the items, like `t[0]`, or annotate a tuple of fixed length"),
            )
        if len(elems) != len(target.elts):
            raise error_at(s, Code.INVALID_ASSIGNMENT, f"cannot unpack {show(t)} into {len(target.elts)} targets")
        for part, elem in zip(target.elts, elems, strict=True):
            lent = s.value in self.borrowed and holds_views(elem)
            if not isinstance(part, ast.Name) and lent:
                raise error_at(
                    part,
                    Code.MOVE_OUT_OF_BORROW,
                    "a list of borrowed items cannot be stored in a field or an element",
                    UNPACK,
                )
            if not isinstance(part, ast.Name):
                self.store_part(part, elem)
                continue
            self.note_change(part)
            var = self.variable(part)[1]
            if var is not None:
                self.unpack_over(part, var, elem, lent)
            self.bind_local(func, part, var, elem, Kind.VIEW if lent else Kind.LOCAL)
        self.destructures[s] = Destructure.UNPACK

    def unpack_over(self, part: ast.Name, var: Var, elem: Type, lent: bool) -> None:
        kind = Kind.VIEW if lent else Kind.LOCAL
        if var.kind is not kind and not (var.kind in (Kind.READ, Kind.OWN) and not lent):
            raise mismatch(part, elem, part.id, var.type)
        if var.type == elem:
            return
        if not wrapped_by(elem, var.type):
            raise mismatch(part, elem, part.id, var.type)
        assert isinstance(var.type, OptT | UnionT)
        self.wraps[part] = var.type

    def unpacked_fields(self, s: ast.Assign, t: Type) -> tuple[Type, ...]:
        if isinstance(t, ClassT) and s in self.unpacked:
            return tuple(self.classes[t.name].fields.values())
        return t.elems if isinstance(t, TupleT) else ()

    def target_type(self, target: ast.expr) -> Type | None:
        if isinstance(target, ast.Name):
            var = self.variable(target)[1]
            return None if var is None else var.type
        if (
            not isinstance(target, ast.Attribute | ast.Subscript)
            or not self.is_variable_place(target)
            or self.partial_kind(target.value, ast.Dict) is not None
        ):
            raise error_at(target, Code.INVALID_ASSIGNMENT, "a tuple assigns variables, fields and list or dict items")
        return self.place_type(target)

    def store_part(self, target: ast.expr, t: Type) -> None:
        require_assignable(target, t, self.writable_place(target))
        self.types[target] = t

    def writable_place(self, target: ast.expr) -> Type:
        self.note_change(target)
        self.check_writable(target)
        return self.place_type(target)

    def swap(self, s: ast.Assign) -> None:
        target = s.targets[0]
        assert isinstance(target, ast.Tuple)
        if any(isinstance(n, ast.Call) for n in walk(target)):
            raise error_at(s, Code.INVALID_ASSIGNMENT, "the places in a swap cannot contain calls")
        left, right = target.elts
        self.note_change(left)
        self.note_change(right)
        lt, rt = self.place_type(left), self.place_type(right)
        self.check_writable(left)
        self.check_writable(right)
        if lt != rt:
            raise error_at(s, Code.INVALID_ASSIGNMENT, f"cannot swap {show(lt)} with {show(rt)}")
        self.destructures[s] = Destructure.SWAP

    def stmt_AnnAssign(self, s: ast.AnnAssign) -> None:
        if not isinstance(s.target, ast.Name):
            raise error_at(s, Code.INVALID_ASSIGNMENT, "an annotated assignment needs a plain variable")
        if s.value is None:
            raise error_at(s, Code.INVALID_ASSIGNMENT, f"`{s.target.id}` needs a value")
        self.assign(s.target, s.value, self.resolve(s.annotation))

    def set_by_method(self, target: ast.expr) -> bool:
        base = self.owner_type(target)
        if base is None:
            return False
        if isinstance(target, ast.Subscript):
            return all(self.method_of(base, name) is not None for name in ("__getitem__", "__setitem__"))
        return self.property_setter(target, base) is not None

    def read_again(self, place: ast.expr) -> ast.expr:
        read = copied(place, {id(n) for n in walk(place) if isinstance(n, FunctionValue)})
        if is_place(read):
            read.ctx = ast.Load()
        twins = dict(side_by_side(place, read))
        for old, new in twins.items():
            if isinstance(old, ast.Name) and isinstance(new, ast.Name) and old in self.bindings.keys:
                self.bindings.keys[new] = self.bindings.keys[old]
            elif isinstance(old, ast.Call) and isinstance(new, ast.Call) and old in self.keyed:
                self.keyed[new] = self.keyed_again(self.keyed[old], twins)
            elif isinstance(old, ast.Subscript) and isinstance(new, ast.Subscript) and old in self.entered:
                self.entered.add(new)
        return read

    def keyed_again(self, keyed: Keyed, twins: dict[ast.AST, ast.AST]) -> Keyed:
        keys = twins[keyed.keys]
        assert isinstance(keys, ast.ListComp)
        if keyed.hidden is None:
            return Keyed(keys, None)
        name, source = keyed.hidden
        twin = twins.get(source)
        return Keyed(keys, (name, twin if isinstance(twin, ast.expr) else self.read_again(source)))

    def augmented_assignment(self, s: ast.AugAssign) -> None:
        target, right = s.target, s.value
        read = self.read_again(target)
        parts = list(zip(access_path(target), access_path(read), strict=True))
        value = placed(ast.BinOp(read, s.op, right), s)
        object.__setattr__(s, "__class__", ast.Assign)
        assign = cast(ast.Assign, s)
        targets: list[ast.expr] = [target]
        assign.targets, assign.value, assign.type_comment = targets, value, None
        del vars(assign)["target"], vars(assign)["op"]
        self.stmt_Assign(assign)
        self.once[assign] = self.evaluated_once(parts, right)

    def evaluated_once(self, parts: list[tuple[ast.expr, ast.expr]], value: ast.expr) -> Once:
        owners = parts[:-1]
        by_library = any(self.library_type(self.types.get(part)) for part, _ in owners)
        held = [i for i, (part, _) in enumerate(owners) if self.runs_code(part)]
        if not by_library and (held or any(isinstance(part, ast.Subscript) for part, _ in owners)):
            held = [len(owners) - 1]
        walked = parts[held[-1] + 1 :] if held else parts
        keys = [
            (p.slice, r.slice)
            for p, r in walked
            if isinstance(p, ast.Subscript) and isinstance(r, ast.Subscript) and p not in self.tuple_indexes
        ]
        return Once([owners[i] for i in held], [pair for pair in keys if self.key_once(pair[0], value)])

    def runs_code(self, part: ast.expr) -> bool:
        if not is_place(part) or part in self.entered:
            return True
        return self.calls_method(part)

    def calls_method(self, part: ast.expr) -> bool:
        by_library = isinstance(part, ast.Subscript) and self.library_type(self.types.get(part.value))
        return (part in self.rewrites or part in self.lookups) and not by_library

    def makes(self, e: ast.expr) -> bool:
        return any(isinstance(n, ast.expr) and (isinstance(n, ast.Call) or self.calls_method(n)) for n in walk(e))

    def twins_once(self, twins: Twins) -> dict[ast.stmt | ast.expr, Once]:
        held = {e: [same for same in groups if self.makes(same[0])] for e, groups in twins.items()}
        return {e: Once(same, changed=self.uses.get(same[0][0]) is Mode.INOUT) for e, same in held.items() if same}

    def key_once(self, key: ast.expr, value: ast.expr) -> bool:
        if isinstance(key, ast.Constant):
            return False
        computed = any(isinstance(n, ast.expr) and n in self.rewrites for n in walk(key))
        if computed or not isinstance(key, ast.Name | ast.Attribute):
            return True
        var = self.named_variable(key)
        if not isinstance(key, ast.Name) or var is None or var.kind is Kind.GLOBAL or is_copy(var.type):
            return impure(value)
        return self.gives_another(key, value) or self.lends_to_change(key, value)

    def lends_to_change(self, name: ast.Name, value: ast.expr) -> bool:
        lent = [n for n in walk(value) if isinstance(n, ast.Name) and self.uses.get(n) is Mode.INOUT]
        return self.is_among(name, lent)

    def operator_augmented(self, s: ast.AugAssign) -> bool:
        method = BINARY.get(type(s.op))
        t = None if method is None else self.changed_type(s.target)
        if method is None or t is None:
            return False
        optional = isinstance(t, OptT) and not isinstance(s.target, ast.Subscript)
        known = optional and not isinstance(self.narrowed.get(self.path_key(s.target) or "", t), OptT)
        return known or (isinstance(t, ClassT | DynT) and self.method_of(t, method) is not None)

    def changed_type(self, target: ast.expr) -> Type | None:
        if not isinstance(target, ast.Subscript):
            return self.place_type(target)
        base = self.owner_type(target)
        if isinstance(target.slice, ast.Slice) or isinstance(base, VarTupleT):
            return None
        return base.elem if isinstance(base, ListT) else base.value if isinstance(base, DictT) else None

    def keep_root(self, s: ast.AugAssign) -> None:
        root = access_path(s.target)[0]
        if not isinstance(root, ast.Name) or not self.gives_another(root, s.value):
            return
        if root is not s.target or not is_copy(self.place_type(root)):
            raise error_at(
                s.value,
                Code.INVALID_ASSIGNMENT,
                f"this gives `{root.id}` another value before `{source_text(s.target)}` is changed",
                help_only(f"assign `{root.id}` in a statement of its own"),
            )

    def stmt_AugAssign(self, s: ast.AugAssign) -> None:
        self.keep_root(s)
        self.typed_augmented(s.target)
        if self.set_by_method(s.target) or self.operator_augmented(s):
            self.augmented_assignment(s)
            return
        self.note_change(s.target)
        target = self.place_type(s.target)
        self.check_writable(s.target)
        self.require_same_target(s.target, s.value)
        joined = (isinstance(target, ListT) and isinstance(s.op, ast.Add)) or (
            isinstance(target, DictT) and isinstance(s.op, ast.BitOr)
        )
        poured = joined and shared_items(target)
        taken = poured and not self.is_variable_place(s.value)
        value = self.held_value(s.value, self.expr(s.value, target, Mode.OWN if taken else Mode.READ))
        listed = joined and type(target) is ListT and type(value) is not ListT
        if listed and self.loopable(value):
            s.value = self.listed_over(s.value, value, "+=")
            value = self.expr(s.value, target, Mode.READ)
        result = target if taken and value == target else self.binop_type(s.op, target, value, s)
        if result != target:
            raise error_at(
                s, Code.INVALID_ASSIGNMENT, f"this would change the type from {show(target)} to {show(result)}"
            )

    def stmt_Expr(self, s: ast.Expr) -> None:
        if isinstance(s.value, ast.Yield):
            self.yielded(s.value)
            return
        if s.value in self.entered:
            self.expr(s.value, None, Mode.READ)
            return
        self.discarded.add(s.value)
        if not isinstance(s.value, ast.Call | ast.Await):
            raise error_at(s, Code.UNSUPPORTED_SYNTAX, "an expression statement must be a call")
        self.expr(s.value, None, Mode.OWN)

    def stmt_If(self, s: ast.If) -> None:
        matched = self.matches.get(s)
        if matched is not None:
            self.check_match(matched)
        self.branches(s)

    def branches(self, s: ast.If | ast.While) -> None:
        self.condition(s.test)
        when_true, when_false = self.narrowing(s.test)
        if isinstance(s, ast.While):
            exits = self.loop(s.body, when_true)
            self.after_loop(s, self.narrowed_block(s.orelse, when_false), exits)
            return
        before = dict(self.narrowed)
        ends = [self.narrowed_block(s.body, when_true)]
        kept, self.narrowed = self.narrowed, before
        ends.append(self.narrowed_block(s.orelse, {**when_false, **self.otherwise.get(s, {})}))
        self.narrowed = {k: t for k, t in self.narrowed.items() if k in kept}
        reached = [end for end in ends if end is not None]
        if reached:
            self.narrow(common(reached))
        self.note_unended(s.body, ends[1])
        self.note_unended(s.orelse, ends[0])

    def stmt_Assert(self, s: ast.Assert) -> None:
        self.condition(s.test)
        if s.msg is not None and self.expr(s.msg, STR, Mode.READ) != STR:
            raise error_at(s.msg, Code.INVALID_ARGUMENT_TYPE, "an assert message must be a str")

    def stmt_While(self, s: ast.While) -> None:
        self.kill_assigned(s.body, lent=True)
        self.branches(s)

    def yielded(self, y: ast.Yield) -> None:
        func = self.current()
        assert isinstance(func.ret, IterT)
        self.types[y] = NONE
        if y.value is None:
            raise error_at(
                y,
                Code.INVALID_GENERATOR,
                f"`{func.name}` yields {show(func.ret.item)}, and a bare `yield` gives None",
            )
        if func.ret.item == INFERRED:
            self.first_yield(func, y.value)
            return
        t = self.expr(y.value, func.ret.item, Mode.OWN)
        if t != func.ret.item:
            raise error_at(
                y.value, Code.INVALID_RETURN_TYPE, f"`{func.name}` yields {show(func.ret.item)}, got {show(t)}"
            )

    def first_yield(self, func: Func, value: ast.expr) -> None:
        assert isinstance(func.ret, IterT)
        t = self.expr(value, None, Mode.OWN)
        if t == NONE:
            kind = "AsyncIterator" if isinstance(func.ret, AsyncIterT) else "Iterator"
            raise error_at(
                value, Code.INVALID_GENERATOR, f"`{func.name}` yields values; an `{kind}[None]` yields nothing"
            )
        func.ret = type(func.ret)(func.ret.func, t)

    def is_lambda_func(self, func: Func) -> bool:
        lifted = self.lifted.get(func.name)
        return lifted is not None and lifted.lam

    def infer_return(self, func: Func, s: ast.Return) -> None:
        if s.value is None or is_none(s.value):
            self.bare_returns.setdefault(func.name, s)
            return
        t = self.first_return(func, s.value)
        if t == NONE:
            raise returns_nothing(func, s)
        if self.bare_returns.pop(func.name, None) is not None:
            self.widen_return(func, t)
        func.ret = self.returning(func, t)

    def widen_return(self, func: Func, t: Type) -> None:
        if func.node.returns is None and t != NONE and not isinstance(t, OptT):
            self.returns_as(func, OptT(t))

    def returns_as(self, func: Func, t: Type) -> None:
        self.choices.result = t
        raise Again()

    def join_return(self, func: Func, got: Type, value: ast.expr) -> None:
        if func.node.returns is not None or got == NONE or func.lends is not RefMode.NEVER or func.generator:
            return
        have = func.returned
        none = isinstance(have, OptT) or isinstance(got, OptT)
        parts = [
            part for t in (have, got) if t is not None for part in members_of(t.inner if isinstance(t, OptT) else t)
        ]
        if self.only_false(func):
            parts = [FALSE if part == BOOL else part for part in parts]
        self.returns_as(func, self.union_type(value, merged_literals(list(dict.fromkeys(parts))), none))

    def only_false(self, func: Func) -> bool:
        returns = [n.value for n in own_nodes(func.node) if isinstance(n, ast.Return)]
        flags = [flag for v in returns if v is not None and (flag := bool_literal(v)) is not None]
        return bool(flags) and not any(flags)

    def end_open(self, func: Func) -> None:
        returned = func.returned
        if func.node.returns is not None or func.generator or self.is_lambda_func(func) or returned in (NONE, INFERRED):
            return
        if isinstance(returned, OptT) or not may_fall_off(func.node.body, self.never):
            return
        self.returns_as(func, OptT(returned))

    def close_end(self, func: Func) -> None:
        if func.node.returns is not None or not isinstance(func.returned, OptT) or func.generator:
            return
        if not self.is_lambda_func(func) and may_fall_off(func.node.body):
            end = func.node.body[-1] if func.node.body else func.node
            func.node.body.append(placed(ast.Return(placed(ast.Constant(None), end)), end))

    def first_return(self, func: Func, value: ast.expr) -> Type:
        if func.lends is RefMode.NEVER:
            return self.owned_return(func, value, None)
        lent = not isinstance(value, ast.IfExp) and (self.is_variable_place(value) or self.lends(value))
        if not lent:
            self.module.modes.refuse(func.name)
            raise CompileError()
        return self.expr(value, None, Mode.INOUT if func.lends is RefMode.CHANGE else Mode.READ)

    def close_return(self, func: Func) -> None:
        if func.returned != INFERRED or self.is_lambda_func(func):
            return
        for value in [s.value for s in own_nodes(func.node) if isinstance(s, ast.Return) and s.value is not None]:
            self.types[value] = NONE
        func.ret = self.result_without_value(func)

    def stmt_Return(self, s: ast.Return) -> None:
        func = self.current()
        self.refuse_return(func, s)
        if func.returned == INFERRED and not self.is_lambda_func(func):
            self.infer_return(func, s)
        elif func.ret == INFERRED and s.value is not None:
            func.ret = self.expr(s.value, None, Mode.OWN)
        elif s.value is None:
            if func.returned != NONE:
                message = f"`{func.name}` must return {show(func.returned)}"
                fix = Fix("write `return None`", Applicability.SAFE, (replaced(s, "return None"),))
                raise error_at(s, Code.INVALID_RETURN_TYPE, message, fix if isinstance(func.returned, OptT) else None)
        else:
            self.returned_value(func, s, s.value)

    def returned_value(self, func: Func, s: ast.Return, value: ast.expr) -> None:
        ret = func.returned
        if func.generator:
            raise error_at(
                value,
                Code.INVALID_GENERATOR,
                f"generator `{func.name}` cannot return a value; a `for` loop never sees it",
                Fix("end it with a bare `return`", Applicability.SAFE, (replaced(s, "return"),)),
            )
        if ret == NONE and is_none(value):
            self.types[value] = NONE
            return
        if ret == NONE:
            raise returns_nothing(func, s)
        if is_none(value):
            self.widen_return(func, ret)
        if func.lends is not RefMode.NEVER:
            self.lent_return(func, value)
            return
        t = self.owned_return(func, value, ret)
        if t != ret:
            self.join_return(func, t, value)
            message = f"`{func.name}` must return {show(ret)}, got {show(t)}"
            raise error_at(s, Code.INVALID_RETURN_TYPE, message, float_fix(value, t, ret))

    def owned_return(self, func: Func, value: ast.expr, ret: Type | None) -> Type:
        if self.gives_lent(value) and self.can_lend(func.name, func.node) and self.module.modes.request(func):
            raise CompileError()
        if ret is not None and holds_views(ret) and self.can_lend(func.name, func.node):
            return self.view_return(func, value, ret)
        return self.expr(value, ret, Mode.OWN)

    def gives_lent(self, value: ast.expr) -> bool:
        if isinstance(value, ast.IfExp):
            return self.gives_lent(value.body) or self.gives_lent(value.orelse)
        return self.lends(value)

    def lent_return(self, func: Func, value: ast.expr) -> None:
        ret = func.returned
        if isinstance(value, ast.IfExp):
            self.each_branch(value, lambda branch: self.lent_return(func, branch))
            self.types[value] = ret
            return
        if is_none(value) and isinstance(ret, OptT):
            self.read_as(value, ret)
            return
        lent = self.is_variable_place(value) or self.lends(value)
        t = self.expr(value, None, Mode.INOUT if lent and func.lends is RefMode.CHANGE else Mode.READ)
        if not lent or t not in (ret, present(ret)):
            lender = self.called_function(value)
            self.module.modes.rely(func.name, None if lender is None else lender.name)
            raise CompileError()
        stored = method_call(value)
        if stored is not None and func.lends is RefMode.CHANGE and self.called_function(value) is None:
            self.expr(stored[1].value, None, Mode.INOUT)

    def stmt_Try(self, s: ast.Try) -> None:
        self.kill_assigned(s.body)
        self.block(s.body)
        for handler in s.handlers:
            self.catches[handler] = tuple(caught(handler))
            for name in self.catches[handler]:
                self.known_exception(handler.type or handler, name)
            if handler.name is not None:
                self.check_name(handler.name, handler)
                self.current().vars[self.bindings.handlers[handler]] = self.caught_variable(handler, handler.name)
            self.handling += 1
            self.block(handler.body)
            self.handling -= 1
            self.reject_shared_note(handler)
        self.block(s.orelse)

    def reject_shared_note(self, handler: ast.ExceptHandler) -> None:
        if handler.name is None:
            return
        key = self.bindings.handlers[handler]
        if key in self.noted and self.bindings.rebinds(handler):
            raise error_at(
                self.noted[key],
                Code.SHARED_REFERENCE,
                f"`{handler.name}` is assigned or deleted in this handler, so it holds a copy of the exception, and a "
                "bare `raise` would not show the note, which CPython does",
                help_only(f"give the new value another name and leave `{handler.name}` as the caught exception"),
            )
        if key in self.noted and key in self.handed:
            raise error_at(
                self.noted[key],
                Code.SHARED_REFERENCE,
                f"`{handler.name}` is stored or passed on in this handler, and CPython would show the note there too, "
                "where typethon holds a copy that does not change",
                help_only(f"add the note before `{handler.name}` is stored or passed on, or store a new exception"),
            )

    def caught_variable(self, handler: ast.ExceptHandler, name: str) -> Var:
        errors = self.catches[handler]
        if len(errors) != 1 or errors[0] not in self.module.thrown.bases:
            return Var(Kind.LOCAL, EXCEPTION, name)
        for sub, changed in self.module.thrown.overrides.items():
            if errors[0] in ancestors(self.exceptions[sub], self.exceptions):
                raise error_at(
                    handler,
                    Code.UNSUPPORTED_SYNTAX,
                    f"`{name}` may be a `{sub}`, whose `{changed}` typethon cannot call through `{errors[0]}` yet",
                    help_only(f"catch `{sub}` in a handler of its own"),
                )
        return Var(Kind.BORROW, ClassT(errors[0]), name)

    def stmt_Break(self, s: ast.Break | ast.Continue) -> None:
        if not self.loops:
            raise error_at(s, Code.INVALID_LOOP, "`break` and `continue` must be inside a loop")
        leaving = self.exits[-1]
        (leaving.breaks if isinstance(s, ast.Break) else leaving.continues).append(dict(self.narrowed))

    stmt_Continue = stmt_Break

    def stmt_Pass(self, s: ast.Pass) -> None:
        pass

    def stmt_Delete(self, s: ast.Delete) -> None:
        for target in s.targets:
            if isinstance(target, ast.Name):
                self.deleted_name(target)
            elif isinstance(target, ast.Subscript):
                self.deleted(target)
            else:
                raise error_at(s, Code.INVALID_INDEX, "`del` removes a variable, a dict key, a list item or a slice")

    def deleted_name(self, target: ast.Name) -> None:
        var = self.variable(target)[1]
        if var is None:
            message = f"`{target.id}` is not a variable of this function, so `del` finds nothing"
            raise error_at(target, Code.UNRESOLVED_REFERENCE, message)
        if var.kind not in DELETABLE:
            what = f"{var.kind.value} `{target.id}`"
            message = f"`del` removes a local variable or a parameter, not {what}"
            raise error_at(target, Code.INVALID_ASSIGNMENT, message)
        self.kill_paths(set(), {self.path_key(target)})
        self.types[target] = var.type

    def deleted(self, target: ast.Subscript) -> None:
        base = self.owner_type(target)
        decl = self.typed_decl(base)
        if decl is not None:
            self.typed_delete(target, decl)
            return
        if base is not None and self.item_change(target, base, "__delitem__", []):
            return
        if isinstance(target.slice, ast.Slice):
            self.slice_target(target)
            return
        t = self.changed(target)
        if isinstance(t, ListT):
            self.types[target] = self.list_item(t, target.slice)
            return
        if not isinstance(t, DictT):
            raise error_at(target, Code.INVALID_INDEX, f"`del` removes a dict key or a list item, got {show(t)}")
        self.key_of(t, target.slice)
        self.types[target] = t.value

    def key_of(self, t: DictT, key: ast.expr) -> None:
        if self.expr(key, t.key, Mode.READ) != t.key:
            raise error_at(key, Code.INVALID_INDEX, f"a key of {show(t)} must be {show(t.key)}")

    def known_exception(self, node: ast.AST, name: str) -> None:
        if name not in EXCEPTIONS and name not in self.exceptions and name != CATCH_ALL:
            names = ", ".join(EXCEPTIONS)
            raise error_at(
                node,
                Code.INVALID_RAISE,
                f"`{name}` is not an exception typethon knows",
                help_only(f"use one of {names} or an exception class"),
            )

    def raise_cause(self, s: ast.Raise, cause: ast.expr) -> None:
        if isinstance(cause, ast.Constant) and cause.value is None:
            self.causes[s] = None
            return
        if self.expr(cause, EXCEPTION, Mode.READ) != EXCEPTION:
            raise error_at(cause, Code.INVALID_RAISE, "`from` takes an exception or `None`")
        self.kept_cause(cause)
        self.causes[s] = cause

    def read_caught(self, caught: ast.expr) -> None:
        self.expr(caught, None, Mode.READ)

    def caught_object(self, e: ast.expr) -> bool:
        var = self.named_variable(e)
        assert not isinstance(e, ast.Name) or var is None or var.type is not None
        if var is None or not isinstance(var.type, ClassT):
            return False
        return self.bindings.caught_by(e) is not None

    def throws(self, s: ast.Raise, exc: ast.expr) -> bool:
        plain = exc.func if isinstance(exc, ast.Call) else exc
        if isinstance(plain, ast.Name) and self.named_variable(plain) is None and plain.id not in self.funcs:
            if plain.id not in self.module.thrown.bases:
                return False
        t = self.expr(exc, None, Mode.READ if isinstance(exc, ast.Attribute | ast.Subscript) else Mode.OWN)
        if t == EXCEPTION:
            self.uses[exc] = Mode.READ
            return True
        if not isinstance(t, ClassT) or t.name not in self.module.thrown.bases:
            raise error_at(exc, Code.INVALID_RAISE, f"`raise` takes an exception, got {show(t)}")
        if isinstance(exc, ast.Attribute | ast.Subscript):
            text = f"copy.deepcopy({source_text(exc)})"
            raise error_at(
                exc,
                Code.MOVE_OUT_OF_BORROW,
                f"`raise` takes the exception, and `{source_text(exc)}` stays in its owner; raise a copy",
                Fix(f"raise `{text}`", Applicability.UNSAFE, (replaced(exc, text),), (("copy", ""),)),
            )
        self.thrown[s] = t.name
        return True

    def stmt_Raise(self, s: ast.Raise) -> None:
        if s.exc is None:
            if not self.handling:
                raise error_at(
                    s,
                    Code.INVALID_RAISE,
                    "a bare `raise` re-raises the exception being handled, so it belongs inside `except`",
                )
            return
        if s.cause is not None:
            self.raise_cause(s, s.cause)
        if not (self.raises_again(s.exc) or self.throws(s, s.exc)):
            self.raises_builtin(s)

    def raises_again(self, exc: ast.expr) -> bool:
        var = self.named_variable(exc)
        if var is None or var.type != EXCEPTION:
            return self.caught_object(exc)
        self.expr(exc, None, Mode.READ)
        return True

    def raises_builtin(self, s: ast.Raise) -> None:
        name, arg = self.raises[s] = raised(s)
        self.known_exception(s.exc or s, name)
        if arg is None:
            return
        if "KeyError" not in ancestors(name, self.exceptions):
            allowed = (STR, INT) if name == "SystemExit" else (STR,)
            if self.expr(arg, STR, Mode.READ) not in allowed:
                raise error_at(arg, Code.INVALID_RAISE, "an exception message is a str")
            return
        t = self.expr(arg, None, Mode.READ)
        if not hashable(t):
            raise error_at(arg, Code.INVALID_RAISE, f"a KeyError holds the missing key, an {KEY_KINDS}, not {show(t)}")

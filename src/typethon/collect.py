import ast

from typethon.codes import Code
from typethon.consteval import fold
from typethon.context import CheckContext
from typethon.errors import (
    FILE_START,
    Applicability,
    CompileError,
    Fix,
    already_named,
    error_at,
    error_in,
    help_only,
    replaced,
)
from typethon.program import Func, Param, ParamKind, Var, boxed_classes, held_classes
from typethon.resolve import inline_value
from typethon.syntax import (
    BUILTINS,
    IMPORTED_MODULES,
    IMPORTED_NAMES,
    final_type,
    is_callable,
    is_field,
    is_none,
    iterated_type,
    method_decorator,
    unquoted,
    validate_constant_shape,
)
from typethon.types import (
    NONE,
    PRIMS,
    ClassT,
    DynT,
    EnumT,
    FnT,
    IterT,
    Kind,
    ListT,
    Mode,
    NamedT,
    OptT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    dict_type,
    immutable,
    is_copy,
    set_type,
    show,
    union_of,
)

GENERICS = ("list", "dict", "set", "tuple", "Optional", "Union", "Iterator", "Callable")
LENT = "a function value is lent to the call it is passed to, as Rust lends a closure as `&dyn Fn`"
PINNED = "an iterator stays in the variable or loop its generator call made, so it never moves once it has started"
RESERVED = BUILTINS | set(PRIMS) | set(GENERICS) | set(IMPORTED_NAMES) | set(IMPORTED_MODULES)
RESERVED |= {"None", "True", "False"}
MODE_KIND = {Mode.READ: Kind.READ, Mode.INOUT: Kind.INOUT, Mode.OWN: Kind.OWN}


def mismatch(node: ast.AST, got: Type, name: str, declared: Type) -> CompileError:
    return error_at(node, Code.INVALID_ASSIGNMENT, f"cannot assign {show(got)} to `{name}` of type {show(declared)}")


def pair(node: ast.Subscript, message: str) -> list[ast.expr]:
    if not (isinstance(node.slice, ast.Tuple) and len(node.slice.elts) == 2):
        raise error_at(node, Code.INVALID_TYPE_FORM, message)
    return node.slice.elts


def subscripts(node: ast.Subscript) -> list[ast.expr]:
    return node.slice.elts if isinstance(node.slice, ast.Tuple) else [node.slice]


class Collector(CheckContext):
    self_type: ClassT | None
    open_names: set[str]

    def declare(self, func: Func, node: ast.Name | ast.arg, kind: Kind, t: Type) -> None:
        name = node.id if isinstance(node, ast.Name) else node.arg
        self.check_name(name, node)
        func.vars[self.bindings.key(node) if isinstance(node, ast.Name) else name] = Var(kind, t, name)

    def check_main(self) -> None:
        main = self.funcs.get("main")
        if main is None:
            raise error_in(FILE_START, Code.INVALID_ENTRY_POINT, "missing `def main() -> None`")
        if main.params or main.ret != NONE:
            raise error_at(main.node, Code.INVALID_ENTRY_POINT, "`main` takes no parameters and returns None")

    def class_fields(self, node: ast.ClassDef) -> None:
        cls = self.classes[node.name]
        for item in node.body:
            if not is_field(item):
                continue
            assert isinstance(item.target, ast.Name)
            name = item.target.id
            cls.fields[name] = self.resolve(item.annotation)
            if item.value is not None:
                cls.defaults[name] = self.constant_value(item.value, cls.fields[name], name)
            elif cls.defaults:
                raise error_at(
                    item,
                    Code.INVALID_CLASS_DEFINITION,
                    f"field `{name}` needs a default because an earlier field has one, as in CPython",
                )

    def constant_value(self, value: ast.expr, expected: Type | None, name: str) -> ast.expr:
        validate_constant_shape(value, (), "a default value")
        t = self.expr(value, expected, Mode.READ)
        if expected is not None and t != expected:
            raise mismatch(value, t, name, expected)
        return fold(value)

    def class_order(self) -> list[str]:
        order: list[str] = []
        state: dict[str, str] = {}
        boxed = boxed_classes(self.classes)

        def visit(name: str) -> None:
            if state.get(name) == "done":
                return
            if state.get(name) == "active":
                raise error_at(
                    self.classes[name].node,
                    Code.INVALID_CLASS_DEFINITION,
                    f"class `{name}` contains itself by value",
                    help_only(f"make the field `{name} | None`, which holds it on the heap, or hold it in a list"),
                )
            state[name] = "active"
            for target, optional in [e for t in self.classes[name].fields.values() for e in held_classes(t)]:
                if not (optional and target in boxed):
                    visit(target)
            state[name] = "done"
            order.append(name)

        for name in self.classes:
            visit(name)
        return order

    def resolve(self, node: ast.expr, allow_none: bool = False) -> Type:
        node = unquoted(node)
        named = self.named_type(node.id) if isinstance(node, ast.Name) else None
        if named is not None:
            return named
        if allow_none and is_none(node):
            return NONE
        if isinstance(node, ast.BinOp) and isinstance(node.op, ast.BitOr):
            return self.resolve_optional(node)
        if isinstance(node, ast.Subscript) and isinstance(node.value, ast.Name) and node.value.id in GENERICS:
            return getattr(self, f"generic_{node.value.id}")(node)
        if final_type(node) is not node:
            raise error_at(
                node,
                Code.INVALID_TYPE_FORM,
                "`Final` marks a module constant; a local or a field cannot be declared final",
            )
        raise error_at(node, Code.INVALID_TYPE_FORM, f"unknown type `{ast.unparse(node)}`")

    def generic_list(self, node: ast.Subscript) -> Type:
        return ListT(self.resolve(node.slice))

    def generic_set(self, node: ast.Subscript) -> Type:
        return set_type(self.resolve(node.slice), node)

    def generic_tuple(self, node: ast.Subscript) -> Type:
        parts = subscripts(node)
        if len(parts) == 2 and isinstance(parts[1], ast.Constant) and parts[1].value is Ellipsis:
            return VarTupleT(self.resolve(parts[0]))
        return TupleT(tuple(self.resolve(e) for e in parts))

    def named_type(self, name: str) -> Type | None:
        if name == "Self":
            return self.self_type
        if name in self.open_names:
            return DynT(name)
        if name in self.classes:
            return ClassT(name)
        if name in self.enums:
            return EnumT(name)
        if name in self.record_nodes:
            return self.record_type(name)
        return PRIMS.get(name)

    def record_type(self, name: str) -> NamedT:
        if name in self.records:
            return self.records[name]
        node = self.record_nodes[name]
        if name in self.resolving:
            raise error_at(
                node,
                Code.INVALID_CLASS_DEFINITION,
                f"NamedTuple `{name}` contains itself by value",
                help_only("hold it in a list, which can be empty"),
            )
        self.resolving.add(name)
        fields = [item for item in node.body if is_field(item)]
        elems = tuple(self.resolve(f.annotation) for f in fields)
        self.records[name] = NamedT(elems, name, tuple(ast.unparse(f.target) for f in fields))
        self.resolving.discard(name)
        return self.records[name]

    def defaults_of(self, node: ast.ClassDef, scope: dict[str, ast.expr]) -> None:
        t = self.record_type(node.name)
        fields = [item for item in node.body if is_field(item)]
        self.record_defaults[node.name] = [
            None if f.value is None else self.constant_value(inline_value(f.value, scope), ft, ast.unparse(f.target))
            for f, ft in zip(fields, t.elems, strict=True)
        ]

    def resolve_optional(self, node: ast.BinOp) -> Type:
        return self.union(node, [node.left, node.right])

    def generic_Optional(self, node: ast.Subscript) -> Type:
        return self.union(node, [node.slice, ast.Constant(None)])

    def generic_Union(self, node: ast.Subscript) -> Type:
        return self.union(node, subscripts(node))

    def union(self, node: ast.expr, parts: list[ast.expr]) -> Type:
        nones = sum(map(is_none, parts))
        members: list[Type] = []
        for part in parts:
            t = NONE if is_none(part) else self.resolve(part)
            nones += isinstance(t, OptT)
            t = t.inner if isinstance(t, OptT) else t
            members += t.members if isinstance(t, UnionT) else [] if t == NONE else [t]
        if nones > 1:
            raise error_at(node, Code.INVALID_TYPE_FORM, "`None` appears twice in this type")
        bases = {name: c.base for name, c in self.classes.items() if c.base is not None}
        inner = members[0] if len(members) == 1 else union_of(members, node, bases)
        return OptT(inner) if nones else inner

    def generic_Iterator(self, node: ast.Subscript) -> Type:
        raise error_at(
            node,
            Code.PINNED_ITERATOR,
            "`Iterator[...]` is only the return type of a generator function",
            help_only(PINNED),
        )

    def generic_Callable(self, node: ast.Subscript) -> Type:
        raise error_at(node, Code.LENT_FUNCTION, "`Callable[...]` is only the type of a parameter", help_only(LENT))

    def callable_type(self, node: ast.Subscript) -> FnT:
        parts = pair(node, "a `Callable` lists its parameter types and its return type, like `Callable[[int], str]`")
        if not isinstance(parts[0], ast.List):
            raise error_at(
                parts[0], Code.INVALID_TYPE_FORM, "a `Callable` lists its parameter types, like `Callable[[int], str]`"
            )
        return FnT(tuple(self.resolve(p) for p in parts[0].elts), self.resolve(parts[1], allow_none=True))

    def return_type(self, node: ast.FunctionDef, name: str) -> Type:
        assert node.returns is not None
        item = iterated_type(unquoted(node.returns))
        if item is None:
            return self.resolve(node.returns, allow_none=True)
        t = self.resolve(item, allow_none=True)
        if t == NONE:
            raise error_at(item, Code.INVALID_GENERATOR, f"`{name}` yields values; an `Iterator[None]` yields nothing")
        return IterT(name, t)

    def generic_dict(self, node: ast.Subscript) -> Type:
        parts = pair(node, "a dict type needs a key and a value type, like `dict[str, int]`")
        key, value = (self.resolve(e) for e in parts)
        return dict_type(key, value, node)

    def method_signatures(self, node: ast.ClassDef) -> None:
        self.self_type = ClassT(node.name)
        fields = self.classes[node.name].fields
        for item in node.body:
            if not isinstance(item, ast.FunctionDef):
                continue
            if item.name in fields:
                raise self.field_conflict(item, node.name)
            if f"{node.name}.{item.name}" in self.funcs:
                raise error_at(item, Code.NAME_CONFLICT, f"`{node.name}` already has a method `{item.name}`")
            self.signature(item, node.name)
        self.self_type = None

    def field_conflict(self, item: ast.FunctionDef, owner: str) -> CompileError:
        return error_at(
            item,
            Code.NAME_CONFLICT,
            f"`{item.name}` is already a field of `{owner}`",
            help_only("choose another method name"),
        )

    def signature(self, node: ast.FunctionDef, owner: str | None = None, captured: tuple[Type, ...] = ()) -> Func:
        name = node.name if owner is None else f"{owner}.{node.name}"
        if owner is None and (name in RESERVED or name in self.classes or name in self.funcs):
            raise already_named(node, name, "function")
        func = Func(name, [], self.return_type(node, name), node, owner=owner, decorator=method_decorator(node))
        a = node.args
        defaults: list[ast.expr | None] = [None] * (len(a.args) - len(a.defaults))
        for i, (arg, default) in enumerate(zip(a.args, [*defaults, *a.defaults], strict=True)):
            if i < len(captured):
                self.add_param(func, arg, Param(arg.arg, captured[i], Mode.READ, captured=True))
            else:
                self.parameter(func, arg, default, ParamKind.POSITIONAL)
        if a.vararg is not None:
            self.parameter(func, a.vararg, None, ParamKind.PACKED)
        for arg, default in zip(a.kwonlyargs, a.kw_defaults, strict=True):
            self.parameter(func, arg, default, ParamKind.KEYWORD)
        self.funcs[name] = func
        return func

    def parameter(self, func: Func, arg: ast.arg, default: ast.expr | None, kind: ParamKind) -> None:
        mode, ann = Mode.READ, arg.annotation
        if isinstance(ann, ast.Subscript) and isinstance(ann.value, ast.Name) and ann.value.id in ("inout", "own"):
            if kind is ParamKind.PACKED:
                raise error_at(
                    ann,
                    Code.INVALID_INOUT,
                    f"`*{arg.arg}` is a new tuple of the extra arguments; it is not `inout` or `own`",
                )
            mode, ann = Mode(ann.value.id), ann.slice
            if is_callable(ann):
                raise error_at(ann, Code.LENT_FUNCTION, f"a function value is lent; it is not `{mode.value}`")
        t = self.callable_type(ann) if is_callable(ann) else self.resolve(ann) if ann is not None else self.self_type
        assert t is not None
        if func.receiver and not func.params and t != self.self_type:
            raise error_at(
                arg,
                Code.INVALID_TYPE_FORM,
                f"`self` is a `{func.owner}`",
                Fix(f"annotate it as `{func.owner}`", Applicability.SAFE, (replaced(ann, func.owner),))
                if ann and func.owner
                else None,
            )
        if default is not None and mode == Mode.INOUT:
            raise error_at(
                default, Code.INVALID_INOUT, "an `inout` parameter has no default; it changes the caller's variable"
            )
        t = VarTupleT(t) if kind is ParamKind.PACKED else t
        value = None if default is None else self.constant_value(default, t, arg.arg)
        self.add_param(func, arg, Param(arg.arg, t, mode, value, kind))

    def add_param(self, func: Func, arg: ast.arg, param: Param) -> None:
        if func.generator and param.mode is Mode.READ and immutable(param.type) and not is_copy(param.type):
            param.mode = Mode.OWN
        func.params.append(param)
        self.declare(func, arg, Kind.CAPTURE if param.captured else MODE_KIND[param.mode], param.type)

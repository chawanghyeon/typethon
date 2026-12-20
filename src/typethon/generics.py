import ast
import copy

from typethon.codes import Code
from typethon.collect import Collector, Instance, abstract_name, pair, subscripts, varying
from typethon.errors import CompileError, Diagnostics, Note, error_at, help_only, span_of
from typethon.inherit import Copies
from typethon.lower import Lowered, lower_function
from typethon.program import LOCALS, CallTarget, Func, FunctionValue, Param
from typethon.resolve import resolve_scopes
from typethon.syntax import ABSTRACT, generic_name, is_callable, named, type_names, union_parts, unquoted
from typethon.types import (
    NONE,
    STR,
    ClassT,
    ClosureT,
    DictT,
    DynT,
    FnT,
    ListT,
    OptT,
    ParamT,
    SetT,
    TupleT,
    Type,
    VarTupleT,
    components,
    show,
)

DEPTH = 32
CONSUMERS = ("sorted", "set", "sum", "min", "max", "any", "all", "enumerate", "zip")
CONTAINERS = {"list": ListT, "set": SetT}


def mentions_param(t: Type) -> bool:
    if isinstance(t, ParamT):
        return True
    if isinstance(t, FnT | ClosureT):
        sig = t.sig if isinstance(t, ClosureT) else t
        return any(map(mentions_param, [*sig.params, sig.ret]))
    return any(map(mentions_param, components(t)))


def contains(t: Type, part: Type) -> bool:
    return t == part or any(contains(c, part) for c in components(t))


def shown_args(func: Func, types: dict[str, Type]) -> str:
    return ", ".join(show(types[p.name]) for p in func.params)


def consumed(parent: ast.AST, node: ast.Name) -> bool:
    if isinstance(parent, ast.For | ast.comprehension):
        return parent.iter is node
    if not isinstance(parent, ast.Call):
        return False
    if isinstance(parent.func, ast.Attribute) and parent.func.attr == "join":
        return parent.args[:1] == [node]
    return named(parent.func, ("zip",)) or (named(parent.func, CONSUMERS) and parent.args[:1] == [node])


class Generics(Collector):
    lowered: Lowered
    free: dict[ast.FunctionDef, list[ast.Name]]
    calls: dict[ast.Call, CallTarget]
    errors: Diagnostics
    depths: dict[str, int]
    copies: Copies

    def not_type_var(self, node: ast.Name) -> None:
        if node.id in self.type_vars:
            raise error_at(
                node,
                Code.INVALID_GENERIC,
                f"`{node.id}` is a type variable; it names a type only in an annotation",
                help_only("call or test the concrete type that the function takes"),
            )

    def call_generic(self, e: ast.Call, generic: Func) -> Type:
        what = f"`{generic.name}`"
        given = self.bind_call(e, generic.params, what)
        self.arity(e, given, len(generic.params), what)
        bound: dict[str, Type] = {}
        got: dict[str, Type] = {}
        later: list[tuple[ast.expr, Param]] = []
        for a, p in zip(given, generic.params, strict=True):
            pattern = generic.patterns.get(p.name)
            if pattern is None:
                got[p.name] = self.argument(a, p.type, p, what)
            elif isinstance(a, FunctionValue):
                later.append((a, p))
            else:
                got[p.name] = self.pattern_argument(a, pattern, p)
                self.unify(pattern, got[p.name], bound, a)
        for a, p in sorted(later, key=lambda item: self.is_lambda(item[0])):
            got[p.name] = self.function_argument(a, p, generic.patterns[p.name], bound)
        types = {
            p.name: self.instance_type(generic, p, got[p.name], bound, a)
            for a, p in zip(given, generic.params, strict=True)
        }
        for a, p in zip(given, generic.params, strict=True):
            if types[p.name] != got[p.name]:
                self.coerce(a, got[p.name], types[p.name], p.mode)
        return self.called(e, self.instantiate(generic, bound, types, e))

    def pattern_argument(self, a: ast.expr, pattern: ast.expr, p: Param) -> Type:
        if self.given_none(a):
            return NONE
        got = self.expr(a, None, p.mode)
        if isinstance(a, ast.Tuple) and abstract_name(pattern) in ABSTRACT and isinstance(got, TupleT):
            if got.elems and len(set(got.elems)) == 1:
                return self.expr(a, VarTupleT(got.elems[0]), p.mode)
        return got

    def argument(self, a: ast.expr, t: Type, p: Param, what: str) -> Type:
        got = self.expr(a, t, p.mode)
        if got != t:
            raise error_at(a, Code.INVALID_ARGUMENT_TYPE, f"`{p.name}` of {what} must be {show(t)}, got {show(got)}")
        return got

    def is_lambda(self, a: ast.expr) -> bool:
        return isinstance(a, FunctionValue) and a.func in self.lifted and self.lifted[a.func].lam

    def function_argument(self, a: ast.expr, p: Param, pattern: ast.expr, bound: dict[str, Type]) -> Type:
        assert isinstance(a, FunctionValue)
        ann = unquoted(pattern)
        if not is_callable(ann):
            raise error_at(a, Code.INVALID_ARGUMENT_TYPE, f"`{p.name}` does not take a function")
        params, ret = pair(ann, "a `Callable` lists its parameter types and its return type")
        if self.is_lambda(a) and isinstance(params, ast.List) and self.unbound(ret, bound):
            given = tuple(self.substituted(part, bound, a) for part in params.elts)
            self.unify(ret, self.lambda_return(a, given), bound, a)
        if not self.is_lambda(a):
            func = self.defined(a.func, a.captures) if a.func in self.lifted else self.funcs[a.func]
            own = func.params[len(a.captures) :]
            if isinstance(params, ast.List) and len(params.elts) == len(own):
                for part, q in zip(params.elts, own, strict=True):
                    self.unify(part, q.type, bound, a)
            self.unify(ret, func.ret, bound, a)
        expected = self.substituted(ann, bound, a)
        got = self.expr(a, expected, p.mode)
        if got != expected:
            raise error_at(
                a, Code.INVALID_ARGUMENT_TYPE, f"`{a.text}` is {show(got)}, but `{p.name}` takes {show(expected)}"
            )
        return got

    def unify(self, pattern: ast.expr, got: Type, bound: dict[str, Type], at: ast.expr) -> None:
        ann = unquoted(pattern)
        if isinstance(ann, ast.Name) and ann.id in self.type_vars:
            self.bind_type_var(ann.id, got, bound, at)
        elif union_parts(ann) is not None:
            self.unify_optional(ann, union_parts(ann) or [], got, bound, at)
        elif isinstance(ann, ast.Subscript) and generic_name(ann) is not None:
            self.unify_generic(ann, generic_name(ann) or "", got, bound, at)
        elif not type_names(ann) & set(self.type_vars):
            return
        else:
            raise self.mismatch(pattern, got, at)

    def bind_type_var(self, name: str, got: Type, bound: dict[str, Type], at: ast.expr) -> None:
        if got == NONE:
            raise error_at(
                at,
                Code.INVALID_GENERIC,
                f"`None` does not say what `{name}` is",
                help_only(f"annotate `{name} | None`"),
            )
        limit = self.bounds.get(name)
        if limit is not None and not self.descends(got, limit):
            raise error_at(
                at, Code.INVALID_ARGUMENT_TYPE, f"`{name}` is bound to `{limit}`, but this argument is {show(got)}"
            )
        if name in bound and bound[name] != got:
            raise error_at(
                at,
                Code.INVALID_ARGUMENT_TYPE,
                f"`{name}` is {show(bound[name])} from an earlier argument, but this argument is {show(got)}",
            )
        bound[name] = got

    def descends(self, t: Type, limit: str) -> bool:
        name = t.name if isinstance(t, ClassT | DynT) and not isinstance(t, ParamT) else None
        while name is not None and name != limit:
            name = self.classes[name].base if name in self.classes else None
        return name == limit

    def unify_optional(
        self, ann: ast.expr, parts: list[ast.expr], got: Type, bound: dict[str, Type], at: ast.expr
    ) -> None:
        rest = [p for p in parts if not (isinstance(p, ast.Constant) and p.value is None)]
        if len(rest) != 1 or len(parts) != 2:
            raise error_at(
                ann, Code.INVALID_GENERIC, "a type variable may appear in `T | None` but not in a wider union yet"
            )
        if got != NONE:
            self.unify(rest[0], got.inner if isinstance(got, OptT) else got, bound, at)

    def unify_generic(self, ann: ast.Subscript, name: str, got: Type, bound: dict[str, Type], at: ast.expr) -> None:
        parts = subscripts(ann)
        if name == "Optional":
            self.unify_optional(ann, [ann.slice, ast.Constant(None)], got, bound, at)
        elif name in CONTAINERS and type(got) is CONTAINERS[name]:
            self.unify(parts[0], components(got)[0], bound, at)
        elif name == "Sequence" and isinstance(got, ListT):
            self.unify(parts[0], got.elem, bound, at)
        elif (name == "Iterable" and isinstance(got, ListT | SetT | DictT)) or (name == "Iterable" and got == STR):
            self.unify(parts[0], STR if got == STR else components(got)[0], bound, at)
        elif name in ("dict", "Mapping") and isinstance(got, DictT) and len(parts) == 2:
            self.unify(parts[0], got.key, bound, at)
            self.unify(parts[1], got.value, bound, at)
        elif name == "tuple":
            self.unify_tuple(ann, parts, got, bound, at)
        else:
            raise self.mismatch(ann, got, at)

    def unify_tuple(
        self, ann: ast.Subscript, parts: list[ast.expr], got: Type, bound: dict[str, Type], at: ast.expr
    ) -> None:
        if varying(parts):
            if not isinstance(got, VarTupleT):
                raise self.mismatch(ann, got, at)
            self.unify(parts[0], got.elem, bound, at)
        elif isinstance(got, TupleT) and len(got.elems) == len(parts):
            for part, t in zip(parts, got.elems, strict=True):
                self.unify(part, t, bound, at)
        else:
            raise self.mismatch(ann, got, at)

    def mismatch(self, pattern: ast.expr, got: Type, at: ast.expr) -> CompileError:
        return error_at(
            at, Code.INVALID_ARGUMENT_TYPE, f"this argument is {show(got)}, which does not fit `{ast.unparse(pattern)}`"
        )

    def unbound(self, pattern: ast.expr, bound: dict[str, Type]) -> list[str]:
        return sorted(type_names(pattern) & set(self.type_vars) - set(bound))

    def instance_type(self, generic: Func, p: Param, got: Type, bound: dict[str, Type], at: ast.expr) -> Type:
        pattern = generic.patterns.get(p.name)
        if pattern is None:
            return p.type
        return got if abstract_name(pattern) in ABSTRACT else self.substituted(pattern, bound, at)

    def substituted(self, pattern: ast.expr, bound: dict[str, Type], at: ast.expr) -> Type:
        missing = self.unbound(pattern, bound)
        if missing:
            raise error_at(
                at,
                Code.INVALID_GENERIC,
                f"no argument says what `{missing[0]}` is",
                help_only(f"pass a value whose type names `{missing[0]}`, such as a variable annotated with it"),
            )
        outer = self.type_args
        self.type_args = bound
        try:
            ann = unquoted(pattern)
            return self.callable_type(ann) if is_callable(ann) else self.resolve(ann)
        finally:
            self.type_args = outer

    def instantiate(self, generic: Func, bound: dict[str, Type], types: dict[str, Type], call: ast.Call) -> Func:
        name = f"{generic.name}({shown_args(generic, types)})"
        if name in self.funcs:
            return self.funcs[name]
        depth = self.depths.get(self.current().name, 0) + 1
        if self.grows(generic, types) or depth > DEPTH:
            raise error_at(
                call,
                Code.LIMIT_EXCEEDED,
                f"`{generic.name}` calls itself with a larger type than it was called with, so it would need endless "
                "copies, one per type",
            )
        self.depths[name] = depth
        node = copy.deepcopy(self.lowered.templates[generic.name])
        node.name = name
        before = set(self.lowered.lifted)
        assert self.lowered.scope is not None
        note = Note(span_of(call), f"in `{generic.name}` called with {shown_args(generic, types)}")
        with self.errors.within(node, note):
            lower_function(node, name, self.lowered.scope, self.lowered, self.fresh)
            for made in [node, *(self.lowered.lifted[n].node for n in set(self.lowered.lifted) - before)]:
                self.free[made] = resolve_scopes(made, self.fresh, self.bindings)
                self.copies[made] = note
        given = {
            p.name: types[p.name] for p in generic.params if abstract_name(generic.patterns.get(p.name)) in ABSTRACT
        }
        func = self.signature(node, None, (), Instance(bound, given))
        func.template = generic.name
        return func

    def grows(self, generic: Func, types: dict[str, Type]) -> bool:
        caller = self.current()
        if generic.name not in (caller.name, caller.template):
            return False
        before = {p.name: p.type for p in caller.params}
        return any(t != before[name] and contains(t, before[name]) for name, t in types.items() if name in before)

    def iterable_uses(self, func: Func) -> None:
        names = {p for p, ann in func.patterns.items() if abstract_name(ann) == "Iterable"}
        if not names:
            return
        parents = {child: parent for parent in ast.walk(func.node) for child in ast.iter_child_nodes(parent)}
        for node in ast.walk(func.node):
            if isinstance(node, ast.Name) and node.id in names and not consumed(parents[node], node):
                raise error_at(
                    node,
                    Code.INVALID_GENERIC,
                    f"`{node.id}` is an `Iterable`, so it can only be looped over",
                    help_only("loop over it with `for`, a comprehension, or sum, sorted, min, max, any, all or join"),
                )

    def emitted(self, func: Func) -> bool:
        if func.patterns and func.template is None:
            return False
        head = func.name.split(LOCALS)[0]
        owner = self.funcs.get(head)
        if owner is not None and owner is not func:
            return self.emitted(owner)
        return not any(mentions_param(t) for t in [*func.type_args.values(), *(p.type for p in func.params), func.ret])

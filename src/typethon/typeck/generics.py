import ast
from collections.abc import Callable

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, Note, error_at, help_only, inside_library, span_of
from typethon.lowering.inherit import Copies, duplicate
from typethon.lowering.lower import Lowered, lower_class, lower_function, method_templates
from typethon.middle.program import LOCALS, CallTarget, Func, FunctionValue, Param, field_params
from typethon.middle.types import (
    NONE,
    STR,
    ClassT,
    ClosureT,
    DictT,
    DynT,
    FnT,
    FrozenSetT,
    ListT,
    Mode,
    OptT,
    ParamT,
    SetT,
    TupleT,
    Type,
    UnionT,
    VarTupleT,
    components,
    immutable,
    parted,
    parts_of,
    show,
)
from typethon.resolve.resolve import defined_before, inline_class_body
from typethon.syntax.astutil import (
    generic_name,
    is_method,
    is_none,
    named,
    named_base,
    source_text,
    subscripts,
    type_arguments,
    type_names,
    union_parts,
    unquoted,
)
from typethon.syntax.walk import children, copied, walk
from typethon.typeck.collect import (
    Collector,
    Instance,
    abstract_name,
    pair,
    varying,
)
from typethon.typeck.context import ClassInstance
from typethon.validate.class_shape import members
from typethon.validate.markers import PROTOCOL_BUILT, abstract_message
from typethon.validate.syntax import (
    ABSTRACT,
    Module,
    is_callable,
)

DEPTH = 32
MAPPING = "__mapping"
SAME_CLASS = "__same"
CONSUMERS = ("sorted", "set", "frozenset", "sum", "min", "max", "any", "all", "enumerate", "zip")
CONTAINERS = {"list": ListT, "set": SetT, "frozenset": FrozenSetT}


def contains(t: Type, part: Type) -> bool:
    return t == part or any(contains(c, part) for c in components(t))


def shown_args(types: dict[str, Type]) -> str:
    return ", ".join(map(show, types.values()))


def consumed(parent: ast.AST, node: ast.Name) -> bool:
    if isinstance(parent, ast.For | ast.comprehension):
        return parent.iter is node
    if not isinstance(parent, ast.Call):
        return False
    if is_method(parent, "join"):
        return parent.args[:1] == [node]
    return named(parent.func, ("zip",)) or (named(parent.func, CONSUMERS) and parent.args[:1] == [node])


class Generics(Collector):
    lowered: Lowered
    free: dict[ast.FunctionDef, list[ast.Name]]
    calls: dict[ast.Call, CallTarget]
    errors: Diagnostics
    depths: dict[str, int]
    copies: Copies
    module: Module
    phase_class: str | None
    func: Func | None
    constant_values: dict[str, ast.expr]

    def start_generics(self, module: Module) -> None:
        self.generic_classes, self.depths, self.bounds = module.generic_classes, {}, {}
        self.instances = {n: ClassInstance(n, tuple(map(ParamT, ps))) for n, ps in self.generic_classes.items()}
        self.class_args = {n: dict(zip(ps, map(ParamT, ps), strict=True)) for n, ps in self.generic_classes.items()}
        self.class_nodes, self.phases, self.phase_class = list(module.classes), [], None

    def not_type_var(self, node: ast.Name) -> None:
        if node.id in self.type_vars:
            raise error_at(
                node,
                Code.INVALID_GENERIC,
                f"`{node.id}` is a type variable; it names a type only in an annotation",
                help_only("call or test the concrete type that the function takes"),
            )

    def given_arguments(self, e: ast.Call, params: list[Param], name: str) -> list[ast.expr]:
        given = self.bind_call(e, params, f"`{name}`")
        self.arity(e, given, len(params), f"`{name}`")
        return given

    def call_generic(self, e: ast.Call, generic: Func, params: list[Param]) -> Type:
        what = f"`{generic.name}`"
        given = self.given_arguments(e, params, generic.name)
        bound = dict(self.class_args.get(generic.owner or "", {}))
        got: dict[str, Type] = {}
        later: list[tuple[ast.expr, Param]] = []
        generic, done = self.sibling_chosen(e, generic, params, given, got)
        if done is not None:
            return done
        given[:] = [a if p.name in got else self.items_read(generic, a, p) for a, p in zip(given, params, strict=True)]
        for a, p in zip(given, params, strict=True):
            pattern = generic.patterns.get(p.name)
            if pattern is None:
                got[p.name] = self.argument(a, p.type, p, what)
            elif isinstance(a, FunctionValue):
                later.append((a, p))
            else:
                got[p.name] = got[p.name] if p.name in got else self.pattern_argument(a, pattern, p)
                self.unify(pattern, got[p.name], bound, a)
        for a, p in sorted(later, key=lambda item: self.is_lambda(item[0])):
            got[p.name] = self.function_argument(a, p, generic.patterns[p.name], bound)
        types = {
            p.name: self.instance_type(generic, p, got[p.name], bound, a) for a, p in zip(given, params, strict=True)
        }
        for a, p in zip(given, params, strict=True):
            if types[p.name] != got[p.name]:
                self.coerce(a, got[p.name], types[p.name], p.mode)
        func = self.instantiate(generic, bound, types, e)
        taken = {p.name: p for p in func.params}
        for a, p in ((a, taken[p.name]) for a, p in zip(given, params, strict=True)):
            if p.mode is Mode.OWN and self.uses.get(a) is Mode.READ and immutable(p.type):
                self.uses[a] = Mode.OWN
        return self.called(e, func)

    def items_read(self, generic: Func, a: ast.expr, p: Param) -> ast.expr:
        kind = abstract_name(generic.patterns.get(p.name))
        if kind != "Iterable" and (kind != "Sequence" or generic.name not in self.errors.shown):
            return a
        held = self.held_by_library(a)
        return a if held is a or (kind == "Sequence" and not isinstance(self.variable_place(held), ListT)) else held

    def sibling_chosen(
        self, e: ast.Call, generic: Func, params: list[Param], given: list[ast.expr], got: dict[str, Type]
    ) -> tuple[Func, Type | None]:
        siblings = {t: self.funcs.get(f"{generic.name}{t}") for t in (MAPPING, SAME_CLASS)}
        pattern = generic.patterns.get(params[0].name) if params else None
        if not any(siblings.values()) or pattern is None or isinstance(given[0], FunctionValue):
            return generic, None
        got[params[0].name] = first = self.pattern_argument(given[0], pattern, params[0])
        variant = siblings[MAPPING] if isinstance(first, DictT) else None
        if self.of_same_class(generic, first):
            variant = siblings[SAME_CLASS]
        if variant is None or variant.patterns:
            return variant or generic, None
        wanted = variant.params[len(variant.params) - len(params)].type
        if len(params) != 1 or first != wanted:
            raise self.mismatch(wanted, first, given[0])
        return variant, self.called(e, variant)

    def of_same_class(self, generic: Func, got: Type) -> bool:
        if not isinstance(got, ClassT | DynT):
            return False
        made = self.template_of(generic.ret)
        return got.name == generic.owner or (made is not None and self.template_of(got) == made)

    def pattern_argument(self, a: ast.expr, pattern: ast.expr, p: Param) -> Type:
        if self.given_none(a):
            return NONE
        got = self.lent(a, None, p)
        if isinstance(a, ast.Tuple) and abstract_name(pattern) in ABSTRACT and isinstance(got, TupleT):
            if got.elems and len(set(got.elems)) == 1:
                return self.lent(a, VarTupleT(got.elems[0]), p)
        return got

    def lent(self, a: ast.expr, t: Type | None, p: Param) -> Type:
        return self.expr(a, t, self.passed(a, p))

    def argument(self, a: ast.expr, t: Type, p: Param, what: str) -> Type:
        got = self.lent(a, t, p)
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
            self.settled(func, a)
            self.unify(ret, func.ret, bound, a)
        expected = self.substituted(ann, bound, a)
        got = self.lent(a, expected, p)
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

    def bind_type_var(self, name: str, got: Type, bound: dict[str, Type], at: ast.AST) -> None:
        if got == NONE:
            raise error_at(
                at,
                Code.INVALID_GENERIC,
                f"`None` does not say what `{name}` is",
                help_only(f"annotate `{name} | None`"),
            )
        limit = self.bounds.get(name)
        if limit is not None and not self.descends(got, limit):
            raise error_at(at, Code.INVALID_ARGUMENT_TYPE, self.out_of_bound(name, got, limit))
        if name in bound and bound[name] != got:
            raise error_at(
                at,
                Code.INVALID_ARGUMENT_TYPE,
                f"`{name}` is {show(bound[name])} from an earlier argument, but this argument is {show(got)}",
            )
        bound[name] = got

    def out_of_bound(self, name: str, got: Type, limit: str) -> str:
        problem = self.protocol_problem(got, limit) if limit in self.module.markers.protocols else None
        if problem is not None:
            return f"`{show(got)}` does not fit the protocol `{limit}`: {problem}"
        return f"`{name}` is bound to `{limit}`, but this argument is {show(got)}"

    def protocol_problem(self, t: Type, proto: str) -> str | None:
        found = self.classes.get(self.bounds.get(t.name, t.name)) if isinstance(t, ClassT | DynT) else None
        if found is None:
            return f"`{show(t)}` is not a class, so it has no members to fit `{proto}`"
        wanted = self.classes[proto]
        for field, ft in wanted.fields.items():
            if found.fields.get(field) != ft:
                return f"`{found.name}` has no field `{field}` of type {show(ft)}"
        for method in members(wanted.node):
            problem = self.method_problem(found.name, proto, method)
            if problem is not None:
                return problem
        return None

    def method_problem(self, cls: str, proto: str, name: str) -> str | None:
        want = self.funcs[f"{proto}.{name}"]
        got = self.funcs.get(f"{cls}.{name}")
        if got is None:
            return f"`{cls}` has no method `{name}`"
        self.settled(got, got.node)
        if got.decorator != want.decorator or not got.stands_for(want):
            return f"`{cls}.{name}` does not take and return what `{proto}.{name}` does"
        return None

    def check_implements(self) -> None:
        markers = self.module.markers
        for cls, bases in markers.implements.items():
            if markers.abstract.get(cls):
                continue
            for base in bases:
                proto = named_base(base) or ""
                problem = self.protocol_problem(ClassT(cls), proto)
                if problem is not None:
                    with self.errors.within():
                        raise error_at(
                            base, Code.INVALID_CLASS_DEFINITION, f"`{cls}` does not fit `{proto}`: {problem}"
                        )

    def require_concrete(self, e: ast.Call) -> None:
        f = e.func
        name = f.id if isinstance(f, ast.Name) else generic_name(f) if isinstance(f, ast.Subscript) else None
        if name is None or name not in self.classes or e in self.assembled or e in self.base_calls:
            return
        markers = self.module.markers
        if name in markers.protocols:
            raise error_at(e, Code.INVALID_CALL, PROTOCOL_BUILT)
        left = markers.abstract.get(name, ())
        if left:
            help_text = f"build a subclass that defines {', '.join(f'`{n}`' for n in left)}"
            raise error_at(e, Code.INVALID_CALL, abstract_message(name, left), help_only(help_text))

    def descends(self, t: Type, limit: str) -> bool:
        if limit in self.module.markers.protocols:
            return self.protocol_problem(t, limit) is None
        name = t.name if isinstance(t, ClassT | DynT) and not isinstance(t, ParamT) else None
        while name is not None and name != limit:
            name = self.classes[name].base if name in self.classes else None
        return name == limit

    def unify_optional(
        self, ann: ast.expr, parts: list[ast.expr], got: Type, bound: dict[str, Type], at: ast.expr
    ) -> None:
        rest = [p for p in parts if not is_none(p)]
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
        elif name in self.generic_classes and self.template_of(got) == name:
            assert isinstance(got, ClassT | DynT)
            for part, t in zip(parts, self.instances[got.name].args, strict=False):
                self.unify(part, t, bound, at)
        else:
            raise self.mismatch(ann, got, at)

    def unify_tuple(
        self, ann: ast.Subscript, parts: list[ast.expr], got: Type, bound: dict[str, Type], at: ast.expr
    ) -> None:
        if varying(parts):
            if not isinstance(got, VarTupleT):
                raise self.mismatch(ann, got, at)
            self.unify(parts[0], got.elem, bound, at)
        elif parted(got) and len(parts_of(got)) == len(parts):
            for part, t in zip(parts, parts_of(got), strict=True):
                self.unify(part, t, bound, at)
        else:
            raise self.mismatch(ann, got, at)

    def mismatch(self, pattern: ast.expr | Type, got: Type, at: ast.expr) -> CompileError:
        shown = source_text(pattern) if isinstance(pattern, ast.expr) else show(pattern)
        return error_at(at, Code.INVALID_ARGUMENT_TYPE, f"this argument is {show(got)}, which does not fit `{shown}`")

    def unbound(self, pattern: ast.expr, bound: dict[str, Type]) -> list[str]:
        return sorted(type_names(pattern) & set(self.type_vars) - set(bound))

    def instance_type(self, generic: Func, p: Param, got: Type, bound: dict[str, Type], at: ast.expr) -> Type:
        pattern = generic.patterns.get(p.name)
        if pattern is None:
            return p.type
        return got if abstract_name(pattern) is not None else self.substituted(pattern, bound, at)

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
        name = f"{generic.name}({shown_args(types)})"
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
        node = copied(self.lowered.templates[generic.name])
        node.name = name.removeprefix(f"{generic.owner}.") if generic.owner else name
        before = set(self.lowered.lifted)
        assert self.lowered.scope is not None
        outer = self.copies.get(self.func.node) if inside_library(call) and self.func is not None else None
        note = outer or Note(span_of(call), f"in `{generic.name}` called with {shown_args(types)}")
        with self.errors.within(node, note):
            lower_function(node, name, self.lowered.scope, self.lowered, self.fresh)
            self.resolve_copies([node], before, note)
        given = {name: t for name, t in types.items() if abstract_name(generic.patterns.get(name)) in ABSTRACT}
        func = self.signature(node, generic.owner, (), Instance(bound, given))
        func.template = generic.name
        return func

    def resolve_copies(self, made: list[ast.FunctionDef], before: set[str], note: Note) -> None:
        for node in [*made, *(self.lowered.lifted[n].node for n in set(self.lowered.lifted) - before)]:
            self.settle_names(node)
            self.copies[node] = note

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
        parents = {child: parent for parent in walk(func.node) for child in children(parent)}
        for node in walk(func.node):
            if isinstance(node, ast.Name) and node.id in names and not consumed(parents[node], node):
                raise error_at(
                    node,
                    Code.INVALID_GENERIC,
                    f"`{node.id}` is an `Iterable`, so it can only be looped over",
                    help_only("loop over it with `for`, a comprehension, or sum, sorted, min, max, any, all or join"),
                )

    def instance(self, t: Type) -> ClassInstance | None:
        return self.instances.get(t.name) if isinstance(t, ClassT | DynT) else None

    def template_of(self, t: Type) -> str | None:
        made = self.instance(t)
        return made.template if made else None

    def generic_in(self, t: Type) -> bool:
        if isinstance(t, ParamT):
            return True
        made = self.instance(t)
        if made is not None:
            return any(map(self.generic_in, made.args))
        if isinstance(t, FnT | ClosureT):
            sig = t.sig if isinstance(t, ClosureT) else t
            return any(map(self.generic_in, [*sig.params, sig.ret]))
        return any(map(self.generic_in, components(t)))

    def instance_named(self, name: str, t: Type | None, at: ast.AST) -> str | None:
        if name not in self.generic_classes:
            return None
        inner = t.inner if isinstance(t, OptT) else t
        members = inner.members if isinstance(inner, UnionT) else (inner,)
        copies = [inst for inst, made in self.instances.items() if made.template == name and inst != name]
        named = [m.name for m in members if isinstance(m, ClassT | DynT)]
        found = [m for m in named if m in self.instances and self.instances[m].template == name]
        found += [inst for m in named for inst in copies if inst != m and self.descends(ClassT(inst), m)]
        if len(found) > 1:
            raise error_at(
                at,
                Code.INVALID_GENERIC,
                f"this value may be `{found[0]}` or `{found[1]}`, and a `{name}` test cannot tell copies of one "
                "generic class apart",
                help_only("give each copy a class of its own, or keep them in separate variables"),
            )
        return found[0] if found else None

    def depth(self, t: Type) -> int:
        made = self.instance(t)
        return 1 + max(map(self.depth, [*components(t), *(made.args if made else ())]), default=0)

    def class_instance(self, node: ast.Subscript) -> ClassT | DynT:
        name = generic_name(node) or ""
        params = self.generic_classes[name]
        parts = type_arguments(node, params)
        args = tuple(self.resolve(p) for p in parts)
        for param, part, t in zip(params, parts, args, strict=True):
            self.bind_type_var(param, t, {}, part)
        return self.instance_of(name, args, node)

    def instance_of(self, name: str, args: tuple[Type, ...], at: ast.AST) -> ClassT | DynT:
        params = self.generic_classes[name]
        if args == tuple(map(ParamT, params)):
            return self.class_type(name)
        bound: dict[str, Type] = {}
        for param, t in zip(params, args, strict=True):
            self.bind_type_var(param, t, bound, at)
        inst = f"{name}[{', '.join(map(show, args))}]"
        if inst not in self.classes:
            if max(map(self.depth, args)) > DEPTH or self.class_grows(name, args):
                raise error_at(
                    at,
                    Code.LIMIT_EXCEEDED,
                    f"`{name}` names itself with a larger type argument, so it would need endless copies, one per type",
                )
            self.instantiate_class(ClassInstance(name, args, Note(span_of(at), f"in `{inst}`")), inst)
            self.subclass_copies(inst, at)
        return self.class_type(inst)

    def subclass_copies(self, inst: str, at: ast.AST) -> None:
        made = self.instances[inst]
        for sub, params in list(self.generic_classes.items()):
            pattern = self.instances.get(self.classes[sub].base or "")
            bound: dict[str, Type] = {}
            if pattern is None or pattern.template != made.template or inst == made.template:
                continue
            if all(self.fits(p, t, bound) for p, t in zip(pattern.args, made.args, strict=True)):
                self.instance_of(sub, tuple(bound[p] for p in params), at)

    def fits(self, pattern: Type, got: Type, bound: dict[str, Type]) -> bool:
        if isinstance(pattern, ParamT):
            limit = self.bounds.get(pattern.name)
            if limit is not None and not self.descends(got, limit):
                return False
            return bound.setdefault(pattern.name, got) == got
        if not self.generic_in(pattern):
            return pattern == got
        pairs = self.parts_of(pattern, got)
        return pairs is not None and all(self.fits(p, t, bound) for p, t in pairs)

    def link_base(self, node: ast.ClassDef) -> None:
        base = node.bases[0] if node.bases else None
        if not isinstance(base, ast.Subscript):
            return
        outer, self.type_args = self.type_args, self.class_args.get(node.name, {})
        try:
            name = self.class_instance(base).name
        finally:
            self.type_args = outer
        self.classes[node.name].base = name
        self.open_names.add(name)

    def instantiate_class(self, made: ClassInstance, inst: str) -> None:
        node = duplicate(self.lowered.class_templates[made.template], self.unpacked)
        node.name = inst
        free = set(self.type_vars) - set(self.generic_classes[made.template])
        self.lowered.templates |= method_templates(node, free)
        before, note = set(self.lowered.lifted), made.note
        assert note is not None
        with self.errors.within(node, note):
            self.resolve_copies(lower_class(node, self.lowered, self.fresh), before, note)
        inline_class_body(node, defined_before(self.constant_values, self.module.constants, node))
        self.instances[inst] = made
        self.class_args[inst] = dict(zip(self.generic_classes[made.template], made.args, strict=True))
        self.declare_class(node)
        self.link_base(node)
        self.class_nodes.append(node)
        with self.aside():
            for phase in self.phases:
                self.class_phase(phase, node)

    def class_phase(self, phase: Callable[[ast.ClassDef], None], node: ast.ClassDef) -> None:
        outer = self.type_args, self.phase_class
        self.type_args, self.phase_class = self.class_args.get(node.name, {}), node.name
        made = self.instances.get(node.name)
        try:
            with self.errors.within(None, made.note if made else None):
                phase(node)
        finally:
            self.type_args, self.phase_class = outer

    def class_grows(self, name: str, args: tuple[Type, ...]) -> bool:
        owner = self.phase_class or (self.func.owner if self.func else None)
        around = self.instances.get(owner or "")
        if around is None or around.template != name:
            return False
        return any(t != a and contains(t, a) for t, a in zip(args, around.args, strict=True))

    def generic_called(self, e: ast.Call) -> str | None:
        f = e.func
        if isinstance(f, ast.Name) and f.id in self.generic_classes and e not in self.assembled:
            return f.id
        return None

    def constructor_params(self, name: str) -> list[Param]:
        init = self.funcs.get(f"{name}.__init__")
        if init is not None:
            return init.params
        return field_params(self.classes[name])

    def construct_generic(self, e: ast.Call, name: str, expected: Type | None) -> Type:
        wanted = self.instance_named(name, expected, e)
        if wanted is not None:
            return self.call_named(e, wanted)
        params = self.constructor_params(name)
        given = self.given_arguments(e, params, name)
        bound: dict[str, Type] = {}
        got = [self.inferred_argument(a, p, bound) for a, p in zip(given, params, strict=True)]
        missing = [p for p in self.generic_classes[name] if p not in bound]
        if missing:
            raise error_at(
                e,
                Code.INVALID_GENERIC,
                f"no argument says what `{missing[0]}` of `{name}` is",
                help_only(f"name the types, as `{name}[{', '.join(self.generic_classes[name])}](...)`"),
            )
        inst = self.instance_of(name, tuple(bound[p] for p in self.generic_classes[name]), e).name
        for a, p, typed in zip(given, self.constructor_params(inst), got, strict=True):
            t = self.lent(a, p.type, p) if typed is None else typed
            if t != p.type and self.coerce(a, t, p.type, p.mode) != p.type:
                raise error_at(
                    a, Code.INVALID_ARGUMENT_TYPE, f"`{p.name}` of `{inst}` must be {show(p.type)}, got {show(t)}"
                )
        init = self.funcs.get(f"{inst}.__init__")
        return self.called(e, init) if init is not None else self.new_object(e, inst)

    def inferred_argument(self, a: ast.expr, p: Param, bound: dict[str, Type]) -> Type | None:
        if not self.generic_in(p.type):
            return self.lent(a, p.type, p)
        if isinstance(a, ast.Constant) and a.value is None:
            return None
        got = self.lent(a, None, p)
        self.unify_type(p.type, got, bound, a)
        return got

    def unify_type(self, pattern: Type, got: Type, bound: dict[str, Type], at: ast.expr) -> None:
        if not self.generic_in(pattern):
            return
        if isinstance(pattern, ParamT):
            self.bind_type_var(pattern.name, got, bound, at)
        elif isinstance(pattern, OptT):
            if got != NONE:
                self.unify_type(pattern.inner, got.inner if isinstance(got, OptT) else got, bound, at)
        else:
            pairs = self.parts_of(pattern, got)
            if pairs is None:
                raise self.mismatch(pattern, got, at)
            for p, g in pairs:
                self.unify_type(p, g, bound, at)

    def parts_of(self, pattern: Type, got: Type) -> list[tuple[Type, Type]] | None:
        made, given = self.instance(pattern), self.instance(got)
        if made is not None:
            if given is None or given.template != made.template:
                return None
            return list(zip(made.args, given.args, strict=True))
        if type(pattern) is type(got) and len(components(pattern)) == len(components(got)):
            return list(zip(components(pattern), components(got), strict=True))
        return None

    def emitted(self, func: Func) -> bool:
        if func.patterns and func.template is None:
            return False
        head = func.name.split(LOCALS)[0]
        owner = self.funcs.get(head)
        if owner is not None and owner is not func:
            return self.emitted(owner)
        used = [n for n in walk(func.node) if isinstance(n, ast.expr) and n in self.types]
        types = [*(p.type for p in func.params), func.ret, *(v.type for v in func.vars.values())]
        return not any(map(self.generic_in, [*types, *(self.types[n] for n in used)]))

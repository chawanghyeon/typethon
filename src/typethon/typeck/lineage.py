import ast
from collections.abc import Iterable

from typethon.diagnostics.errors import inside_library
from typethon.middle.function_names import public
from typethon.middle.program import Func, Param, ParamKind, completion
from typethon.middle.special import SPECIAL, ancestry, family, method_of
from typethon.middle.typed_keys import TypedDecl
from typethon.middle.types import (
    JSONV,
    PARAMETER,
    STR,
    BoxFnT,
    ClassT,
    ClosureT,
    DictT,
    DynT,
    FnT,
    ListT,
    ParamT,
    Prim,
    TupleT,
    Type,
    components,
    ordered_by,
    plain,
    present,
    runtime_lineage,
)
from typethon.syntax.contracts import lends_unwritten
from typethon.typeck.state import ClassInstance, FnCtxt

PENDING = Prim("the type its calls pass")


def awaits_type(t: Type) -> bool:
    return t == PENDING or any(map(awaits_type, components(t)))


def typed_decl(cx: FnCtxt, t: Type | None) -> TypedDecl | None:
    found = present(t)
    return cx.module.typed_dicts.get(found.name) if isinstance(found, ClassT) else None


def record_names(cx: FnCtxt) -> set[str]:
    return {name for name, c in cx.classes.items() if c.dataclass and not (c.typed and other_keys(cx, ClassT(name)))}


def other_keys(cx: FnCtxt, t: Type, seen: tuple[str, ...] = ()) -> bool:
    if isinstance(t, ClassT):
        cls = cx.classes[t.name]
        inside = cls.typed and t.name not in seen
        return inside and any(other_keys(cx, held, (*seen, t.name)) for held in cls.fields.values())
    if isinstance(t, DictT) and plain(t.key) != STR:
        return True
    return any(other_keys(cx, part, seen) for part in components(t))


def ancestor_classes(cx: FnCtxt, name: str) -> list[str]:
    return ancestry(cx.classes, name)[1:]


def lineage(cx: FnCtxt, name: str) -> list[str]:
    return ancestry(cx.classes, name)


def lineage_of(cx: FnCtxt, t: Type) -> list[str]:
    return lineage(cx, t.name) if isinstance(t, ClassT | DynT) else runtime_lineage(t)


def common_base(cx: FnCtxt, found: list[Type]) -> Type | None:
    classes = [t.name for t in found if isinstance(t, ClassT | DynT) and t.name in cx.classes]
    if not classes or len(classes) != len(found):
        return None
    offered = [n for n in lineage(cx, classes[0]) if n == classes[0] or not cx.classes[n].protocol]
    shared = [n for n in offered if all(n in lineage(cx, c) for c in classes)]
    return DynT(shared[0]) if shared else None


def holds(cx: FnCtxt, base: Type | None, t: ClassT | DynT) -> bool:
    return isinstance(base, DynT) and base.name in lineage(cx, t.name)


def holders(cx: FnCtxt) -> dict[str, set[str]]:
    held: dict[str, set[str]] = {}
    for name, target in cx.boxings:
        held.setdefault(target, set()).add(name)
    links = [*cx.upcasts, *cx.downcasts]
    changed = True
    while changed:
        changed = False
        for source, target in links:
            extra = {y for y in held.get(source, set()) if target in lineage(cx, y)} - held.get(target, set())
            if extra:
                held.setdefault(target, set()).update(extra)
                changed = True
    return held


def conforming(cx: FnCtxt, base: str) -> set[str]:
    return holders(cx).get(base, set())


def of_any_type(cx: FnCtxt, func: Func) -> bool:
    return not func.type_args.keys().isdisjoint(cx.type_vars)


def can_lend(cx: FnCtxt, func: Func) -> bool:
    name, node, exports = func.name, func.node, cx.module.exports
    unlisted = exports is not None and "." not in name and name not in exports
    inside = lends_unwritten(node) or inside_library(node)
    return cx.module.executable or inside or of_any_type(cx, func) or not public(name) or unlisted


def from_library(cx: FnCtxt, func: Func) -> bool:
    return completion(func.node) is not None or made_by_library(cx, func.owner or "")


def of_library(func: Func) -> bool:
    return func.node.lineno < 1


def library_type(cx: FnCtxt, t: Type | None) -> bool:
    return isinstance(t, ClassT) and made_by_library(cx, t.name)


def extending(cx: FnCtxt, owner: str) -> list[str]:
    return [c for c in cx.classes if c != owner and owner in lineage(cx, c)]


def made_by_library(cx: FnCtxt, name: str) -> bool:
    made = cx.instances.get(name)
    return made is not None and made.template in cx.errors.shown


def of_library_class(cx: FnCtxt, name: str) -> bool:
    outer = cx.errors.shown.get(name, name).partition(".")[0]
    return made_by_library(cx, name) or outer not in cx.classes or inside_library(cx.classes[name].node)


def library_template(cx: FnCtxt, func: Func) -> bool:
    generic = func.owner in cx.generic_classes or (bool(func.patterns) and func.template is None)
    return generic and (func.name in cx.errors.shown or of_library(func))


def class_type(cx: FnCtxt, name: str) -> ClassT | DynT:
    if name in cx.type_vars:
        return ParamT(name)
    return DynT(name) if name in cx.open_names else cx.libraries.object_type(name)


def stored_function(cx: FnCtxt, recv: Type, attr: str) -> bool:
    if not isinstance(recv, ClassT | DynT) or recv.name not in cx.classes:
        return False
    return isinstance(present(cx.classes[recv.name].fields.get(attr)), BoxFnT)


def made_instance(cx: FnCtxt, t: Type) -> ClassInstance | None:
    return cx.instances.get(t.name) if isinstance(t, ClassT | DynT) else None


def seen_as(cx: FnCtxt, got: Type, template: str | None) -> Type:
    if template is None or not isinstance(got, ClassT | DynT) or got.name not in cx.classes:
        return got
    made = [n for n in lineage(cx, got.name) if n in cx.instances and cx.instances[n].template == template]
    return got if not made or made[0] == got.name else class_type(cx, made[0])


def template_of(cx: FnCtxt, t: Type) -> str | None:
    made = made_instance(cx, t)
    return made.template if made else None


def type_parameters(cx: FnCtxt, t: Type) -> set[str]:
    if isinstance(t, ParamT):
        return {t.name}
    made = made_instance(cx, t)
    sig = t.sig if isinstance(t, ClosureT) else t
    parts: Iterable[Type] = components(t)
    if made is not None:
        parts = made.args
    elif isinstance(sig, FnT):
        parts = [*sig.params, sig.ret]
    return {name for part in parts for name in type_parameters(cx, part)}


def generic_in(cx: FnCtxt, t: Type) -> bool:
    return bool(type_parameters(cx, t))


def parameter_mark(cx: FnCtxt, types: Iterable[Type]) -> str:
    return PARAMETER if any(PARAMETER in name for t in types for name in type_parameters(cx, t)) else ""


def pending(p: Param) -> bool:
    return p.type == PENDING or (p.kind in (ParamKind.PACKED, ParamKind.KWARGS) and PENDING in components(p.type))


def unresolved(func: Func) -> bool:
    return any(map(pending, func.params))


def overrides(cx: FnCtxt, func: Func) -> list[Func]:
    owner, name = func.owner, func.node.name
    if owner is None or name in SPECIAL or name == "__init__":
        return []
    others = [f for f in cx.funcs.values() if f.node.name == name and f.owner is not None and f.owner != owner]
    related = [f for f in others if f.owner in lineage(cx, owner) or owner in lineage(cx, f.owner or "")]
    return [f for f in related if len(f.params) == len(func.params)]


def unbuilt(cx: FnCtxt, name: str) -> bool:
    init = cx.funcs.get(f"{name}.__init__")
    if init is None:
        return name in cx.constructed
    return unresolved(init) or init.node in cx.errors.broken


def getter_of(cx: FnCtxt, e: ast.expr, base: Type) -> Func | None:
    found = method_named(cx, base, e.attr) if isinstance(e, ast.Attribute) else None
    return found if found is not None and found.decorator == "property" else None


def method_named(cx: FnCtxt, t: Type, name: str) -> Func | None:
    if not isinstance(t, ClassT | DynT):
        return None
    return method_of(cx.funcs, cx.bounds.get(t.name, t.name), name)


def orders_by_user(cx: FnCtxt, t: Type) -> bool:
    return isinstance(t, ClassT) and method_named(cx, t, "__lt__") is not None


def orders_objects(cx: FnCtxt, t: Type, methods: tuple[str, ...] = ("__lt__",)) -> bool:
    def own(name: str) -> bool:
        return name != JSONV.name and any(method_named(cx, ClassT(name), method) is not None for method in methods)

    return isinstance(t, ListT | TupleT) and ordered_by(t, own)


def no_truth_method(cx: FnCtxt, t: Type) -> bool:
    return all(method_named(cx, t, name) is None for name in ("__bool__", "__len__"))


def written_class(cx: FnCtxt, name: str) -> bool:
    made = cx.instances.get(name)
    return name in cx.classes and (made is None or all(generic_in(cx, t) for t in made.args))


def below(cx: FnCtxt, base: str, cls: str) -> bool:
    if cls in lineage(cx, base):
        return False
    return any(base in ancestor_classes(cx, name) for name in family(cx.classes, DynT(cls)))


def field_of_items(cx: FnCtxt, t: Type | None) -> str | None:
    made = cx.instances.get(t.name) if isinstance(t, ClassT) else None
    return None if made is None else cx.libraries.contained.get(cx.errors.shown.get(made.template, ""))

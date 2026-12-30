import ast
from collections.abc import Callable
from functools import partial
from typing import TypeVar

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, already_named, error_at, help_only, inside_library
from typethon.lowering.lowered import Lowered
from typethon.middle.function_names import INIT, LOCALS, field_local, for_python, public
from typethon.middle.library import QUALIFIER
from typethon.middle.program import Class, Definitions, FnDef, Fresh, Func, FunctionValue, Program, completion
from typethon.middle.special import ENTERING, SETTER, SPECIAL
from typethon.middle.types import BYTES, SCALARS, AsyncIterT, FrozenSetT, Kind, TupleT, Type, VarTupleT, made_of, show
from typethon.resolve.resolve import (
    Resolved,
    defined_before,
    inline_class_body,
    inline_constants,
    inline_defaults,
    resolve_constants,
)
from typethon.syntax.astutil import is_shared, placed
from typethon.syntax.names import identifiers
from typethon.syntax.walk import walk
from typethon.typeck.annotations import constant_type, constant_value, defaults_of, resolve
from typethon.typeck.any_copies import reject_changed_copies
from typethon.typeck.assignments import share_captures, share_mutability
from typethon.typeck.awaits import closes_later
from typethon.typeck.bare_types import report_bare
from typethon.typeck.blocks import block
from typethon.typeck.broken_bodies import report_contracts
from typethon.typeck.callee import typed_call
from typethon.typeck.choices import check_until_settled, restore, state_of
from typethon.typeck.collect import (
    check_main,
    class_fields,
    class_order,
    field_conflict,
    method_signatures,
    signature,
    written_fields,
)
from typethon.typeck.dispatch import check_dispatch, dispatched, link_protocols
from typethon.typeck.enum_calls import own_texts
from typethon.typeck.expressions import coerce, condition, expr
from typethon.typeck.first_uses import learn_captured, learn_outside, report_early
from typethon.typeck.generics import iterable_uses
from typethon.typeck.inferred_params import (
    report_fields,
    report_loose_records,
    report_pending,
    report_results,
    settle_result,
)
from typethon.typeck.instances import (
    check_implements,
    class_instance,
    class_phase,
    declare_class,
    emitted,
    link_base,
    settle_bounds,
    subclass_copies,
)
from typethon.typeck.lasting_copies import withhold_copies
from typethon.typeck.library_objects import delegates, walked_list
from typethon.typeck.lineage import PENDING, from_library, generic_in, library_template, of_any_type, unresolved
from typethon.typeck.named_calls import invoke
from typethon.typeck.narrowing import iterator_of
from typethon.typeck.never_returns import ending_fixes
from typethon.typeck.open_types import report_loose, unfilled, uninferred
from typethon.typeck.places import learn_late
from typethon.typeck.renames import free_of_definition
from typethon.typeck.returns import close_end, close_return, end_open, settle_open
from typethon.typeck.shown import refuse_unusable
from typethon.typeck.state import Entries, FnCtxt
from typethon.typeck.statements import stmt
from typethon.typeck.stores import twins_once
from typethon.typeck.variables import RESERVED, UNSHADOWED, reads_unbuilt
from typethon.typeck.whole_arguments import tell_shown
from typethon.validate.class_shape import lifts_methods
from typethon.validate.module import Module
from typethon.validate.syntax import frozen_displays
from typethon.validate.type_names import type_var_bound

T = TypeVar("T")


def offered(func: Func) -> bool:
    name = func.name.rpartition(".")[2]
    sibling = completion(func.node) is not None and QUALIFIER in name.strip("_")
    return (public(func.name) and not sibling) or for_python(func.name) or name in ENTERING or name.startswith(SETTER)


def read_in_place(cx: FnCtxt, func: Func) -> bool:
    unreached = cx.module.executable or from_library(cx, func) or of_any_type(cx, func)
    return delegates(func) and (unreached or walked_list(cx, func) is not None)


def drop_uncompiled(cx: FnCtxt) -> None:
    generic = {name for name, c in cx.instances.items() if any(generic_in(cx, arg) for arg in c.args)}
    unstored = cx.module.markers.protocols - cx.stored_protocols
    dropped = generic | unstored | set(cx.type_vars)
    cx.funcs = {name: f for name, f in cx.funcs.items() if f.owner not in unstored}
    cx.classes = {name: c for name, c in cx.classes.items() if name not in dropped}
    for held in cx.classes.values():
        held.protocols = held.protocols - unstored


def split_definitions(cx: FnCtxt) -> Definitions:
    funcs, classes = {name: f for name, f in cx.funcs.items() if name in cx.checked}, dict(cx.classes)
    cx.funcs = {name: f for name, f in funcs.items() if emitted(cx, f)}
    drop_uncompiled(cx)
    generic = {name: f for name, f in funcs.items() if name not in cx.funcs}
    written = {name for name, f in generic.items() if f.node not in cx.copies and not library_template(cx, f)}
    outside = {name: held for name, held in classes.items() if name not in cx.classes}
    return Definitions(generic, outside, frozenset(written))


def of_compiler(node: ast.AST) -> bool:
    return inside_library(node) or is_shared(node)


def on_demand(cx: FnCtxt, func: Func) -> bool:
    owner, _, method = func.name.rpartition(".")
    rules = cx.libraries.class_rules.get(owner.partition("[")[0])
    kept = {func.name, written_name(func), method}.isdisjoint(cx.module.called) and func.name != INIT
    return of_compiler(func.node) and kept and (rules is None or method not in rules.called_from_c)


def checked_program(cx: FnCtxt) -> Program:
    collect_items(cx)
    cx.tried |= {f.name for f in cx.funcs.values() if read_in_place(cx, f) or library_template(cx, f)}
    tried = cx.tried | {f.name for f in special_methods(cx) if from_library(cx, f)}
    plain = [f for f in cx.funcs.values() if f.node not in cx.copies and f.name not in tried and not on_demand(cx, f)]
    check_all(cx, [*(f for f in plain if f.name == INIT), *(f for f in plain if f.name != INIT)])
    report_unsettled(cx)
    refuse_unusable(cx)
    check_implements(cx)
    publish_values(cx)
    if not cx.module.executable:
        for func in [f for f in cx.funcs.values() if f.node in cx.copies and offered(f)]:
            trial(cx, func)
    with cx.errors.within():
        check_dispatch(cx)
    mark_recursive_generators(cx)
    check_exports(cx)
    tell_shown(cx)
    walked = {f.owner: name for f in cx.funcs.values() if f.owner and (name := walked_list(cx, f)) is not None}
    generic = split_definitions(cx)
    order = [name for name in class_order(cx) if name in cx.classes]
    return Program(
        classes=cx.classes,
        class_order=order,
        walked=walked,
        enums=cx.enums,
        members=cx.members,
        funcs=cx.funcs,
        types=cx.types,
        uses=cx.uses,
        calls=cx.calls,
        arguments=cx.arguments,
        tuple_indexes=cx.tuple_indexes,
        tuple_slices=cx.tuple_slices,
        destructures=cx.destructures,
        fresh_subscripts=cx.fresh_subscripts,
        wraps=cx.wraps,
        unwrapped=cx.unwrapped,
        absent=cx.absent,
        nothing=cx.nothing,
        for_loops=cx.for_loops,
        truthy=cx.truthy,
        comprehensions=cx.comprehensions,
        formats=cx.formats,
        receivers=cx.receivers,
        frozen=cx.frozen,
        bindings=cx.bindings,
        keyed=cx.keyed,
        entered=cx.entered,
        raises=cx.raises,
        catches=cx.catches,
        exports=cx.module.exports,
        constants=cx.exported,
        exceptions=cx.exceptions,
        class_rules=cx.libraries.class_rules,
        runs_first=(INIT, *cx.libraries.runs_first),
        thrown=cx.thrown,
        postponed=cx.module.postponed,
        boxes=cx.boxes,
        views=cx.views,
        lookups=cx.lookups,
        boxings={(c, t) for c, t in cx.boxings if c in cx.classes and t in cx.classes},
        records={name: (t, cx.record_defaults[name]) for name, t in cx.records.items()},
        lifted_records={name: node for name, node in cx.record_nodes.items() if lifts_methods(node)},
        texts=own_texts(cx),
        copies=cx.copies,
        rewrites=cx.rewrites,
        truths=cx.truths,
        reflected=cx.reflected,
        once=cx.once | twins_once(cx, cx.lowered.twins),
        value_reads=cx.value_reads,
        opened=cx.opened_reads,
        taken_in=cx.taken_in,
        json_calls=cx.json_calls,
        scopes=cx.lowered.scopes,
        lent_items=cx.lent_items,
        taken_slices=cx.taken_slices,
        recut=cx.recut,
        refilters=cx.refilters,
        bound_values=cx.bound_values,
        causes=cx.causes,
        crossed=cx.crossed,
        guards=cx.guards,
        silent=ending_fixes(cx),
        generic=generic,
    )


def beside(cx: FnCtxt, n: ast.AST) -> list[ast.AST]:
    if isinstance(n, ast.ExceptHandler):
        return [cx.guards[n]] if n in cx.guards else []
    if not isinstance(n, ast.expr):
        return []
    made = [r[n] for r in (cx.rewrites, cx.truths) if n in r]
    given = cx.arguments.get(n, []) if isinstance(n, ast.Call) else []
    filters = [cx.refilters[n]] if n in cx.refilters else []
    return [*(part for rewrite in made for part in (*rewrite.before, rewrite.call)), iterator_of(n), *given, *filters]


def nodes_checked(cx: FnCtxt, func: Func) -> dict[ast.AST, None]:
    found: dict[ast.AST, None] = {}
    waiting: list[ast.AST] = [func.node]
    while waiting:
        top = waiting.pop()
        fresh = [] if top in found else [n for n in walk(top) if n not in found]
        found |= dict.fromkeys(fresh)
        waiting += [part for n in fresh for part in beside(cx, n) if part not in found]
    return found


def calls_in(cx: FnCtxt, func: Func) -> list[ast.Call]:
    return [n for n in nodes_checked(cx, func) if isinstance(n, ast.Call)]


def names_called(cx: FnCtxt, func: Func) -> list[str]:
    nodes = [n for n in nodes_checked(cx, func) if isinstance(n, ast.expr)]
    targets = [cx.calls.get(n) for n in nodes if isinstance(n, ast.Call)]
    values = [cx.bound_values.get(n, n) for n in nodes]
    passed = [v.func for v in values if isinstance(v, FunctionValue)]
    return [*(t.name for t in targets if isinstance(t, FnDef)), *passed]


def publish_values(cx: FnCtxt) -> None:
    init = cx.funcs.get(INIT)
    if init is not None:
        for name in cx.module.values:
            if name in init.vars:
                init.vars[name].kind = Kind.GLOBAL


def made_iterators(cx: FnCtxt, func: Func) -> list[str]:
    targets = [cx.calls.get(n) for n in calls_in(cx, func)]
    return [t.name for t in targets if isinstance(t, FnDef) and cx.funcs[t.name].generator]


def mark_recursive_generators(cx: FnCtxt) -> None:
    made = {name: made_iterators(cx, f) for name, f in cx.funcs.items() if f.generator and name in cx.checked}
    for name, targets in made.items():
        reached, stack = set(), list(targets)
        while stack:
            current = stack.pop()
            if current not in reached:
                reached.add(current)
                stack += made.get(current, [])
        cx.funcs[name].recursive = name in reached


def check_once(cx: FnCtxt, func: Func) -> None:
    if func.name in cx.checked or unresolved(func):
        return
    cx.checked.add(func.name)
    if func.node in cx.errors.broken:
        return
    with cx.errors.within(func.node, cx.copies.get(func.node)):
        check_until_settled(cx, func, partial(check_body, cx))
    if func.node in cx.errors.hurt:
        cx.errors.broken.add(func.node)


def check_aside(cx: FnCtxt, func: Func) -> None:
    with cx.aside():
        check_once(cx, func)


def check_all(cx: FnCtxt, pending: list[Func]) -> None:
    while pending:
        for func in pending:
            check_once(cx, func)
        library_specials(cx)
        lifted = [f for name, f in cx.funcs.items() if name in cx.lifted and name not in cx.checked]
        specials = [f for f in special_methods(cx) if not from_library(cx, f)]
        shown = [cx.funcs[name] for name in sorted((cx.trying or set()) & set(cx.funcs) - cx.checked)]
        found = {f.name: f for f in [*called_copies(cx), *dispatched(cx), *lifted, *specials, *shown]}
        pending = [f for f in found.values() if not unresolved(f)]


def written_name(func: Func) -> str:
    owner, _, method = func.name.rpartition(".")
    return f"{owner.partition('[')[0]}.{method}"


def special_methods(cx: FnCtxt) -> list[Func]:
    return [
        f
        for f in cx.funcs.values()
        if f.owner is not None
        and f.name not in cx.tried
        and (f.name.rpartition(".")[2] in SPECIAL or written_name(f) in cx.module.called)
        and f.name not in cx.checked
        and f.node not in cx.errors.broken
    ]


def called_copies(cx: FnCtxt) -> list[Func]:
    funcs = [f for name, f in cx.funcs.items() if name in cx.checked and name not in cx.followed]
    cx.followed |= {f.name for f in funcs}
    called = dict.fromkeys(name for f in funcs for name in names_called(cx, f))
    return [cx.funcs[name] for name in called if name in cx.funcs and name not in cx.checked]


def trial(cx: FnCtxt, func: Func) -> None:
    errors, before, funcs = cx.errors, (set(cx.checked), set(cx.followed)), dict(cx.funcs)
    cx.errors = Diagnostics()
    cx.errors.shown, cx.errors.forms, cx.errors.broken = errors.shown, errors.forms, set(errors.broken)
    states = {name: state_of(f) for name, f in funcs.items() if name not in cx.checked}
    outer, cx.trying = cx.trying, set()
    check_all(cx, [func])
    cx.trying = outer
    if cx.errors.found or cx.errors.broken - errors.broken:
        cx.unusable |= dict.fromkeys([func.name], *cx.errors.found[:1])
        for name in states.keys() & cx.checked:
            restore(funcs[name], states[name])
        (cx.checked, cx.followed), cx.funcs = before, funcs
    cx.errors = errors


def stand_in_class(cx: FnCtxt, name: str, node: ast.Assign) -> None:
    stand_in = placed(ast.ClassDef(name, [], [], [ast.Pass()], []), node)
    cx.classes[name] = Class(name, {}, stand_in)
    bound = type_var_bound(node)
    if bound is None:
        return
    assert isinstance(node.value, ast.Call)
    written = node.value.keywords[0].value
    if bound not in cx.classes or bound in cx.type_vars:
        raise error_at(
            written,
            Code.INVALID_GENERIC,
            f"`{bound}` is not a class of this module, so it cannot bound `{name}`",
        )
    if bound in cx.generic_classes:
        params = ", ".join(cx.generic_classes[bound])
        raise error_at(
            written,
            Code.INVALID_GENERIC,
            f"`{bound}` is generic, so it is a class for each type and cannot bound `{name}`",
            help_only(f"take `{bound}[{params}]` as the type of the parameter, in place of `{name}`"),
        )
    cx.bounds[name] = bound


def each_class(cx: FnCtxt, phase: Callable[[FnCtxt, ast.ClassDef], None]) -> None:
    done: set[str] = set()
    i = 0
    while i < len(cx.class_nodes):
        base_first(cx, phase, cx.class_nodes[i], done)
        i += 1
    cx.phases.append(phase)


def base_first(cx: FnCtxt, phase: Callable[[FnCtxt, ast.ClassDef], None], node: ast.ClassDef, done: set[str]) -> None:
    if node.name in done:
        return
    done.add(node.name)
    base = cx.classes[node.name].base
    if base is not None:
        base_first(cx, phase, cx.classes[base].node, done)
    class_phase(cx, phase, node)


def constructed_fields(cx: FnCtxt, node: ast.ClassDef) -> None:
    if node.name not in cx.constructed:
        return
    init = cx.funcs.get(f"{node.name}.__init__")
    if init is None:
        return
    if reads_unbuilt(cx, init):
        cx.reading_values.append(node)
        return
    constructor_fields(cx, node)


def names_lost(name: str, lost: set[str]) -> bool:
    return not lost.isdisjoint(identifiers(name))


def forget_lost(table: dict[str, T], lost: set[str]) -> None:
    for name in [name for name in table if names_lost(name, lost)]:
        del table[name]


def owner_name(cx: FnCtxt, func: Func) -> str:
    head = func.name.split(LOCALS)[0]
    return cx.funcs.get(head, func).owner or head


def forget_signatures(cx: FnCtxt, lost: set[str], classes: set[str]) -> None:
    for name, func in list(cx.funcs.items()):
        types = [func.ret, *(p.type for p in func.params)]
        if not names_lost(owner_name(cx, func), lost) and not any(names_lost(show(t), classes) for t in types):
            continue
        cx.errors.members.add(name.rpartition(".")[2])
        cx.errors.broken.add(func.node)
        del cx.funcs[name]


def drop_failed(cx: FnCtxt) -> None:
    types = {*cx.classes, *cx.enums, *cx.record_nodes}
    lost = cx.module.settle(cx.errors)
    left = cx.errors.survivors(cx.class_nodes)
    cx.class_nodes = [node for node in cx.class_nodes if node in left and not names_lost(node.name, lost)]
    cx.reading_values = [node for node in cx.reading_values if node in cx.class_nodes]
    forget_signatures(cx, lost, lost & types)
    forget_lost(cx.classes, lost)
    forget_lost(cx.instances, lost)
    forget_lost(cx.class_args, lost)
    forget_lost(cx.records, lost)
    forget_lost(cx.constant_values, lost)
    forget_lost(cx.constructed, lost)
    cx.boxings = {pair for pair in cx.boxings if pair[0] in cx.classes and pair[1] in cx.classes}
    cx.bounds = {name: bound for name, bound in cx.bounds.items() if not {name, bound} & lost}
    for held in cx.classes.values():
        held.protocols = held.protocols - lost


def collect_items(cx: FnCtxt) -> None:
    for node in cx.module.classes:
        with cx.errors.within():
            declare_class(cx, node)
    cx.open_names = {c.base for c in cx.classes.values() if c.base is not None}
    cx.open_names |= {name for name, c in cx.classes.items() if c.protocol}
    for name, node in cx.type_vars.items():
        with cx.errors.within():
            stand_in_class(cx, name, node)
    constants(cx)
    drop_failed(cx)
    for node in list(cx.module.classes):
        with cx.errors.within():
            link_base(cx, node)
    for name in list(cx.instances):
        with cx.errors.within(None, cx.instances[name].note):
            subclass_copies(cx, name, cx.classes[name].node)
    drop_failed(cx)
    each_class(cx, class_fields)
    drop_failed(cx)
    for node in cx.module.funcs:
        with cx.errors.within():
            signature(cx, node)
    each_class(cx, method_signatures)
    settle_bounds(cx)
    if cx.module.guard and "main" not in cx.errors.gone:
        with cx.errors.within():
            check_main(cx)
    drop_failed(cx)
    each_class(cx, written_fields)
    each_class(cx, link_protocols)
    each_class(cx, constructed_fields)
    for node in cx.reading_values:
        constructor_fields(cx, node)
    drop_failed(cx)
    for name, bound in cx.bounds.items():
        cx.classes[name].fields = cx.classes[bound].fields
    class_order(cx)


def constructor_fields(cx: FnCtxt, node: ast.ClassDef) -> None:
    func = cx.funcs[f"{node.name}.__init__"]
    if unresolved(func) or func.node in cx.errors.broken:
        return
    with cx.errors.within(func.node):
        check_until_settled(cx, func, partial(check_body, cx))
        if func.node in cx.errors.broken:
            raise CompileError()
        cx.checked.add(func.name)
        spelled = {var.name: var.type for key, var in func.vars.items() if not key.startswith("$")}
        waiting = {name for name, t in cx.classes[node.name].fields.items() if t == PENDING}
        fields = {f: PENDING if f in waiting else spelled[field_local(f)] for f in cx.constructed[node.name]}
        cx.classes[node.name].fields = fields
        for item in node.body:
            if isinstance(item, ast.FunctionDef) and item.name in fields:
                raise field_conflict(item, node.name)


def check_exports(cx: FnCtxt) -> None:
    for name in cx.module.exports or []:
        if name in cx.generic_classes:
            with cx.errors.within():
                raise error_at(
                    cx.classes[name].node,
                    Code.INVALID_EXPORT,
                    f"`{name}` is generic, so typethon compiles a copy only for the types the module uses",
                    help_only("export a class or function that holds the types Python passes"),
                )
        func = cx.funcs.get(name)
        if func is not None and func.patterns:
            with cx.errors.within():
                raise error_at(
                    func.node,
                    Code.INVALID_EXPORT,
                    f"`{name}` is generic, so typethon compiles a copy only for the types the module calls it with",
                    help_only(
                        "export a function that calls it with the types Python passes, and leave it out of `__all__`"
                    ),
                )


def check_body(cx: FnCtxt, func: Func) -> None:
    cx.func = func
    cx.type_args = func.type_args
    if func.patterns and func.template is None:
        iterable_uses(func)
    cx.self_type = cx.libraries.object_type(func.owner) if func.owner else None
    cx.loops = 0
    cx.handling = 0
    cx.partial, cx.early, cx.displays, cx.nones, cx.unlearned, cx.unbound = {}, {}, {}, {}, {}, {}
    cx.open_results.pop(func.name, None)
    cx.empty_returns.pop(func.name, None)
    cx.strict, cx.poisoned = 0, set()
    cx.aliases = []
    cx.narrowed = {}
    cx.killed = []
    cx.exits, cx.endings = [], []
    inlined = cx.inlined.setdefault(func.node, {})
    inlined |= inline_constants(func.node, cx.free[func.node], cx.constant_values)
    cx.declared = {e: cx.constant_types[name] for e, name in inlined.items() if name in cx.constant_types}
    cx.frozen |= frozen_displays(func.node)
    settle_result(cx, func)
    close_end(cx, func)
    block(cx, func.node.body)
    report_early(cx)
    learn_captured(cx)
    learn_outside(cx)
    learn_late(cx)
    report_loose(cx, func)
    if func.node not in cx.errors.broken:
        settle_open(cx, func)
        end_open(cx, func)
        close_return(cx, func)
        unfilled(cx)
        reject_changed_copies(cx, func)
    share_mutability(cx, func)
    share_captures(cx, func)
    if isinstance(func.ret, AsyncIterT):
        closes_later(func)


def crosses(t: Type) -> bool:
    return made_of(t, (*SCALARS, BYTES), TupleT | VarTupleT | FrozenSetT)


def exported_constant(cx: FnCtxt, name: str, value: ast.expr, expected: Type | None) -> Type:
    t = expected or constant_type(cx, value, None)
    if not crosses(t):
        raise error_at(
            value,
            Code.INVALID_EXPORT,
            f"`{name}` is a constant of type {show(t)}, and Python takes only numbers, texts, `bytes` and tuples "
            "and frozensets of them from `__all__`",
            help_only(f'take "{name}" out of `__all__`, or export a function that returns what the caller needs'),
        )
    return t


def declared_constant(cx: FnCtxt, name: str, value: ast.expr) -> ast.expr:
    declared = cx.module.constants[name]
    if name in cx.reserved or name in cx.classes or name in [f.name for f in cx.module.funcs]:
        raise already_named(declared.value, name, "constant", free_of_definition(cx, declared.value, name))
    expected = None if declared.annotation is None else resolve(cx, declared.annotation)
    made = constant_value(cx, value, expected, name)
    if isinstance(expected, VarTupleT | FrozenSetT):
        cx.constant_types[name] = expected
    if offered_unasked(cx, name):
        t = expected or constant_type(cx, value, None)
        cx.exported |= {name: (t, made)} if crosses(t) else {}
    elif name in (cx.module.exports or ()):
        cx.exported[name] = (exported_constant(cx, name, value, expected), made)
    return made


def offered_unasked(cx: FnCtxt, name: str) -> bool:
    exports = cx.module.exports
    if exports is None:
        return not cx.module.executable and public(name)
    return name in exports and name not in cx.module.asked


def drop_hidden(cx: FnCtxt) -> None:
    hidden = cx.module.constants.keys() - cx.module.asked - cx.exported.keys()
    if cx.module.exports is not None:
        cx.module.exports = [name for name in cx.module.exports if name not in hidden]


def declare_constants(cx: FnCtxt) -> None:
    values = cx.constant_values
    for name, value in list(values.items()):
        if name not in values:
            continue
        with cx.errors.within():
            values[name] = declared_constant(cx, name, value)
            continue
        del values[name]
        drop_failed(cx)
    drop_hidden(cx)


def constants(cx: FnCtxt) -> None:
    declared = cx.module.constants
    for node in [*cx.module.funcs, *cx.module.classes]:
        cx.frozen |= frozen_displays(node)
    values = cx.constant_values = resolve_constants({name: c.value for name, c in declared.items()})
    declare_constants(cx)
    for cls in cx.module.classes:
        inline_class_body(cls, defined_before(values, declared, cls))
    for func in cx.module.funcs:
        inline_defaults(func, defined_before(values, declared, func))
    for record in cx.record_nodes.values():
        with cx.errors.within():
            defaults_of(cx, record, defined_before(values, declared, record))


def library_specials(cx: FnCtxt) -> None:
    for func in special_methods(cx) if cx.trying is None else []:
        if from_library(cx, func) and func.name not in cx.tried:
            cx.tried.add(func.name)
            if not delegates(func):
                trial(cx, func)


def report_unsettled(cx: FnCtxt) -> None:
    init = cx.funcs.get(INIT)
    for func, (target, literal) in [] if init is None else [(init, held) for held in init.waiting.values()]:
        with cx.errors.within(func.node):
            raise uninferred(cx, func, target, literal)
    report_pending(cx)
    report_bare(cx)
    report_results(cx)
    report_fields(cx)
    report_loose_records(cx)
    for func in [f for f in cx.funcs.values() if f.name in cx.checked]:
        report_contracts(cx, func)
    withhold_copies(cx)


ENTRIES = Entries(
    expr=expr,
    coerce=coerce,
    condition=condition,
    stmt=stmt,
    call=typed_call,
    invoke=invoke,
    class_instance=class_instance,
    check_aside=check_aside,
)


def check_types(module: Module, lowered: Lowered, resolved: Resolved, fresh: Fresh, errors: Diagnostics) -> Program:
    reserved = RESERVED | module.libraries.reserved
    shadowed = reserved - UNSHADOWED - set(module.libraries.types)
    return checked_program(FnCtxt(module, lowered, resolved, fresh, errors, ENTRIES, reserved, shadowed))

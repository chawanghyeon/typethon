import ast
from collections.abc import Callable, Container

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import Diagnostics, Span, error_at, help_only, span_of
from typethon.lowering.async_loops import Rebound, lower_async_loops, rebound_in
from typethon.lowering.builtin_lowering import BuiltinRewriter
from typethon.lowering.choices import ChoiceRewriter
from typethon.lowering.class_attributes import AttributeReads, lower_class_attributes
from typethon.lowering.closures import lift_closures
from typethon.lowering.constructors import lower_constructor
from typethon.lowering.contexts import Managers, collect_managers, lower_with
from typethon.lowering.dataclass_init import add_initializer, add_orderings, prepare_dataclasses
from typethon.lowering.declared import declare_before_assignment
from typethon.lowering.except_groups import lower_groups
from typethon.lowering.file_lowering import Writers, lower_files
from typethon.lowering.generator_loops import GeneratorLoops
from typethon.lowering.generator_values import GeneratorValues
from typethon.lowering.inherit import declared_fields, duplicate, inherit_classes
from typethon.lowering.iter_calls import IterRewriter
from typethon.lowering.iterables import IterableRewriter, StopValues, YieldedLoops, YieldFromRewriter
from typethon.lowering.iterator_classes import lower_iterators
from typethon.lowering.key_arguments import KeyRewriter
from typethon.lowering.lowered import Lowered, Scope
from typethon.lowering.map_calls import MapRewriter
from typethon.lowering.noted_raises import lower_noted_raises
from typethon.lowering.patterns import ClassPatterns, MatchRewriter, matched_names
from typethon.lowering.templates import TemplateRewriter
from typethon.lowering.unpacking import (
    JoinedLoops,
    NestedTargets,
    Reads,
    SpreadCalls,
    StarRewriter,
    UnpackedItems,
    reads_among,
)
from typethon.lowering.updates import lower_updates
from typethon.middle.function_names import CLASS_METHOD
from typethon.middle.library import Lowering
from typethon.middle.program import completion
from typethon.middle.special import SHOWN_BY
from typethon.middle.types import BUILTIN_CLASSES
from typethon.resolve.resolve import local_names
from typethon.syntax.annotation_parts import generic_params
from typethon.syntax.astutil import in_library, placed
from typethon.syntax.calls import empty_table, starred
from typethon.syntax.expressions import is_none, named
from typethon.syntax.names import loaded_names
from typethon.syntax.new_nodes import loaded, store_name
from typethon.syntax.statements import paired
from typethon.syntax.substitution import renamed
from typethon.syntax.walk import Transformer, copied, walk
from typethon.validate.annotation_names import is_callable
from typethon.validate.builtin_names import BUILTINS
from typethon.validate.class_shape import MATCHED, field_names, initializer, method_decorator, methods_of
from typethon.validate.function_rules import declared_global
from typethon.validate.generator_types import yields
from typethon.validate.module import Module
from typethon.validate.type_names import is_generic


class ChainRewriter(Transformer):
    def __init__(self, fresh: Callable[[], str], chained: dict[str, ast.Assign]) -> None:
        self.fresh = fresh
        self.chained = chained

    def visit_Assign(self, node: ast.Assign) -> ast.stmt | list[ast.stmt]:
        if len(node.targets) == 1:
            return apart(node)
        if isinstance(node.value, ast.Constant):
            return [placed(ast.Assign([target], copied(node.value)), node) for target in node.targets]
        temp = f"$t{self.fresh()}"
        self.chained[temp] = node
        value = ast.Assign([store_name(temp, node)], node.value)
        stores = [ast.Assign([target], loaded(temp, node.value)) for target in node.targets]
        return [placed(s, node) for s in [value, *stores]]


NEW_VALUES = (ast.Call, ast.BinOp, ast.JoinedStr, ast.Compare)


def is_open(e: ast.expr) -> bool:
    return empty_table(e) or is_none(e)


def apart(node: ast.Assign) -> ast.stmt | list[ast.stmt]:
    pairs = paired(node.targets[0], node.value) or []
    names = {t.id for t, _ in pairs if isinstance(t, ast.Name)}
    if len(names) != len(pairs) or not any(is_open(v) for _, v in pairs):
        return node
    given = [(t, v) for t, v in pairs if not is_open(v)]
    if any(loaded_names(v) & names and not isinstance(v, NEW_VALUES) for _, v in given):
        return node
    alone = not loaded_names(node.value) & names and not any(isinstance(n, ast.Call) for _, v in given for n in walk(v))
    first = [] if alone or not given else [together(given, node)]
    left = pairs if alone else [(t, v) for t, v in pairs if is_open(v)]
    return [*first, *(placed(ast.Assign([target], value), node) for target, value in left)]


def together(pairs: list[tuple[ast.expr, ast.expr]], node: ast.Assign) -> ast.stmt:
    targets, values = [t for t, _ in pairs], [v for _, v in pairs]
    if len(pairs) == 1:
        return placed(ast.Assign(targets, values[0]), node)
    target = placed(ast.Tuple(targets, ast.Store()), node.targets[0])
    return placed(ast.Assign([target], placed(ast.Tuple(values, ast.Load()), node.value)), node)


def lower_methods(module: Module, errors: Diagnostics) -> None:
    reported: set[Span] = set()
    for c in module.classes:
        fields = field_names(c)
        for item in methods_of([c]):
            if method_decorator(item) == "classmethod":
                as_static(item, c.name)
            elif method_decorator(item) == "property" and item.name in fields and span_of(item) not in reported:
                reported.add(span_of(item))
                message = f"property `{item.name}` is also a field of `{c.name}`"
                errors.record(error_at(item, Code.NAME_CONFLICT, message, help_only("rename one")))
    if module.attributes:
        reads = AttributeReads(module, errors)
        for node in [*module.classes, *module.funcs]:
            reads.visit(node)


def as_static(node: ast.FunctionDef, owner: str) -> None:
    renamed(node.args.args.pop(0).arg, owner).function(node)
    node.decorator_list = [placed(ast.Name("staticmethod", ast.Load()), node.decorator_list[0])]
    vars(node)[CLASS_METHOD] = True


class PowCalls(Transformer):
    def __init__(self, shadowed: Container[str]) -> None:
        self.shadowed = shadowed

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        plain = not node.keywords and not starred(node.args)
        if named(node.func, ("pow",)) and "pow" not in self.shadowed and plain and len(node.args) == 2:
            return placed(ast.BinOp(node.args[0], ast.Pow(), node.args[1]), node)
        return node


class SetDefaults(Transformer):
    def __init__(self, entered: set[ast.Subscript]) -> None:
        self.entered = entered

    def visit_Call(self, node: ast.Call) -> ast.expr:
        self.generic_visit(node)
        f = node.func
        if not isinstance(f, ast.Attribute) or f.attr != "setdefault" or len(node.args) != 2 or node.keywords:
            return node
        entry = placed(ast.Subscript(f.value, placed(ast.Tuple(node.args, ast.Load()), node), ast.Load()), node)
        self.entered.add(entry)
        return entry


def lower_function(func: ast.FunctionDef, name: str, scope: Scope, lowered: Lowered, fresh: Callable[[], str]) -> None:
    for rewrite in scope.rewrites:
        rewrite(func, local_names(func))
    PowCalls(local_names(func)).visit(func)
    YieldedLoops(fresh, lowered.taken).visit(func)
    opened = GeneratorLoops(fresh, lowered.taken, scope.defined | local_names(func))
    opened.visit(func)
    declare_before_assignment(func)
    GeneratorValues(fresh, lowered, scope).visit(func)
    if "iter" not in scope.defined | local_names(func):
        IterRewriter(fresh, lowered.taken, scope.yielding, scope.reads).visit(func)
    JoinedLoops(fresh, lowered.taken, scope.reads).rewrite(func)
    elsewhere = scope.rebound.names - (local_names(func) - declared_global(func))
    NestedTargets(fresh, func, elsewhere).visit(func)
    lower_with(func, scope.managers, lowered.scopes, fresh)
    lower_async_loops(func, scope.rebound, fresh)
    lower_files(func, scope.sys_imported, scope.own_writers, fresh)
    MatchRewriter(fresh, lowered.matches, scope.classes, scope.reads).visit(func)
    YieldFromRewriter(fresh, lowered.taken).visit(func)
    runs = (scope.defined | scope.methods | callable_names(func)) - scope.yielding
    StopValues(fresh, runs).visit(func)
    ChoiceRewriter(fresh, scope.reads).visit(func)
    BuiltinRewriter(scope.defined | local_names(func)).visit(func)
    TemplateRewriter(lowered.lone, lowered.truncated).visit(func)
    SpreadCalls(fresh, scope.defined - scope.yielding, scope.methods - scope.yielding).visit(func)
    ChainRewriter(fresh, lowered.chained).visit(func)
    UnpackedItems(scope.defined | local_names(func)).visit(func)
    StarRewriter(fresh, lowered.taken, scope.reads).visit(func)
    MapRewriter(fresh, scope.defined | local_names(func), scope.reads, opened).visit(func)
    IterableRewriter(fresh, lowered.taken, scope.yielding, scope.reads).visit(func)
    callables = scope.callables | callable_names(func)
    KeyRewriter(fresh, lowered.keyed, lowered.twins, callables, scope.reads.getters).visit(func)
    SetDefaults(lowered.entered).visit(func)
    lift_closures(func, name, fresh, scope.defined, lowered.lifted)


def yielding(module: Module) -> set[str]:
    methods = methods_of(module.classes)
    plain = {m.name for m in methods if not yields(m)}
    return {f.name for f in module.funcs if yields(f)} | {m.name for m in methods if yields(m)} - plain


def functions(module: Module) -> list[ast.FunctionDef]:
    return [*module.funcs, *methods_of(module.classes)]


def named_functions(module: Module) -> list[tuple[str, ast.FunctionDef]]:
    methods = [(f"{c.name}.{m.name}", m) for c in module.classes for m in c.body if isinstance(m, ast.FunctionDef)]
    return [*((f.name, f) for f in module.funcs), *methods]


def callable_names(func: ast.FunctionDef) -> set[str]:
    defs = {n.name for n in walk(func) if isinstance(n, ast.FunctionDef)}
    params = {a.arg for a in walk(func) if isinstance(a, ast.arg) and is_callable(a.annotation)}
    return defs | params


def lower_class(cls: ast.ClassDef, lowered: Lowered, fresh: Callable[[], str]) -> list[ast.FunctionDef]:
    init = initializer(cls)
    if init is not None:
        lower_constructor(cls, init, lowered)
    assert lowered.scope is not None
    methods = methods_of([cls])
    for method in methods:
        lower_function(method, f"{cls.name}.{method.name}", lowered.scope, lowered, fresh)
    return methods


def method_templates(cls: ast.ClassDef, free: set[str]) -> dict[str, ast.FunctionDef]:
    return {f"{cls.name}.{m.name}": copied(m) for m in methods_of([cls]) if is_generic(m, free)}


def own_writers(module: Module, reads: Reads, rebound: Rebound) -> Writers | None:
    if not any(m.name == "write" and not in_library(m) for m in methods_of(module.classes)):
        return None
    shown = {c.name for c in module.classes if any(m.name in SHOWN_BY for m in methods_of([c]))}
    return Writers(reads, rebound.reads, shown)


def lower_module(module: Module, fresh: Callable[[], str], errors: Diagnostics) -> Lowered:
    lowered = Lowered(errors.text_at, errors.record_kept)
    lower_groups(module, fresh, errors)
    lower_noted_raises(module, fresh)
    for cls in module.classes:
        cls.bases = [b for b in cls.bases if generic_params(b) is None]
    lower_updates(module, errors)
    lower_class_attributes(module, errors)
    prepare_dataclasses(module.classes)
    add_orderings(module, errors)
    inherit_classes(module, lowered.unpacked, lowered.copies, errors)
    written = [m for m in methods_of(module.classes) if m not in lowered.copies]
    lowered.copies |= {m: note for m in written if (note := completion(m)) is not None}
    for cls in module.classes:
        with errors.within():
            add_initializer(cls)
    module.settle(errors)
    lower_methods(module, errors)
    managers = Managers()
    collect_managers(module, managers, errors)
    lower_iterators(module, fresh, errors)
    generic = [c for c in module.classes if c.name in module.generic_classes]
    lowered.class_templates = {c.name: duplicate(c, lowered.unpacked) for c in generic}
    lowered.templates = {f.name: copied(f) for f in module.funcs if is_generic(f, module.type_vars)}
    for cls in module.classes:
        free = set(module.type_vars) - set(module.generic_classes.get(cls.name, ()))
        lowered.templates |= method_templates(cls, free)
    for cls in module.classes:
        init = initializer(cls)
        if init is not None:
            with errors.within():
                lower_constructor(cls, init, lowered)
    module.settle(errors)
    records = {name: declared_fields(c) for name, c in module.records.items()}
    known = matched_names(module.classes) | records
    for cls in module.classes:
        cls.body = [item for item in cls.body if not (isinstance(item, ast.FunctionDef) and item.name == MATCHED)]
    classes = ClassPatterns(known, lowered.class_tests, (*BUILTIN_CLASSES, *module.libraries.types))
    defined = {f.name for f in module.funcs}
    methods = {m.name for m in methods_of(module.classes)}
    functions = [f for _, f in named_functions(module)]
    reads = reads_among(module.classes, functions, module.records.values())
    given = Lowering(functions, module.imported, module.executable, lowered.twins)
    rewrites = module.libraries.rewrites(given)
    rebound = rebound_in([*functions, *managers.inlined.values()], reads.getters)
    lowered.scope = Scope(
        classes,
        BUILTINS | defined,
        yielding(module),
        defined,
        methods,
        reads,
        managers,
        "sys" in module.imported,
        own_writers(module, reads, rebound),
        rewrites,
        rebound,
    )
    for name, func in named_functions(module):
        with errors.within(func):
            lower_function(func, name, lowered.scope, lowered, fresh)
    return lowered

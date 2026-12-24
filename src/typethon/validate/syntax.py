import ast
import operator
import sys
from collections.abc import Callable, Container, Mapping
from functools import partial
from typing import TypeGuard

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Diagnostics,
    Fix,
    already_named,
    error_at,
    help_only,
    import_fix,
    inserted,
    inside_library,
    replaced,
)
from typethon.middle.library import Handle, Libraries
from typethon.middle.program import Enumeration
from typethon.syntax.astutil import (
    access_path,
    calls_builtin,
    caught_classes,
    display_items,
    dotted_name,
    every_arg,
    field_name,
    free_name,
    generic_params,
    is_docstring,
    is_none,
    is_store,
    named,
    named_base,
    order_of,
    placed,
    plain_names,
    source_text,
    stands_for,
    stores_part,
    string_literal,
    takes_type_variables,
    type_arguments,
    type_names,
    unquoted,
)
from typethon.syntax.imports import imported_by
from typethon.syntax.scopes import Comprehension, global_names
from typethon.syntax.walk import Transformer, walk
from typethon.validate.class_shape import (
    DOCSTRING,
    Constant,
    attributes_of,
    base_name,
    constant,
    declared_alias,
    is_async_context_manager,
    is_context_manager,
    is_enum,
    is_field,
    is_record,
    is_type_form,
    methods_of,
    new_type_call,
    refuse_class_arguments,
    type_annotations,
    validate_class,
    validate_enum,
    validate_exception,
    validate_function,
    validate_mixins,
    validate_record,
)
from typethon.validate.dataclass_shape import is_field_call
from typethon.validate.entry_guard import GUARD, is_main_guard, run_target, validate_guards
from typethon.validate.exception_classes import lower_exception_classes
from typethon.validate.exports import declares_exports, export_names, validate_exports
from typethon.validate.generator_types import (
    GeneratorTypes,
    validate_generator,
)
from typethon.validate.imports import (
    ALLOWED_IMPORTS,
    CORE_MODULES,
    IMPORTED_NAMES,
    REFUSED_BUILTINS,
    end_line,
    imported,
    is_allowed_import,
    unavailable_import,
    validate_nested_imports,
)
from typethon.validate.markers import erase_markers, protocol_misuse, protocol_parameters
from typethon.validate.module import Module, forget_names
from typethon.validate.module_values import (
    LITERAL_PARTS,
    builds_at_start,
    built_names,
    declare_value,
    folded,
    module_value_function,
    separate_targets,
    validate_order,
)
from typethon.validate.shared_attributes import settle_classes

if sys.version_info >= (3, 12):
    ALLOWED_IMPORTS.add(("typing", "override"))
ABSTRACT = ("Sequence", "Iterable")
BUILTINS = {
    "len",
    "bool",
    "chr",
    "ord",
    "divmod",
    "pow",
    "round",
    "hex",
    "bin",
    "oct",
    "print",
    "str",
    "bytes",
    "repr",
    "int",
    "float",
    "abs",
    "min",
    "max",
    "range",
    "enumerate",
    "zip",
    "reversed",
    "sorted",
    "sum",
    "any",
    "all",
    "isinstance",
    "callable",
    "next",
    "anext",
    "open",
    "input",
    "hash",
    "format",
    "ascii",
}
BYTEARRAY = "`bytearray` is not supported: a buffer that changes in place would share its storage with every view of it"
FUTURE_HELP = "add `from __future__ import annotations`, so CPython does not evaluate annotations"
TOP_LEVEL_SHAPE = (
    "the top level holds def, class, imports, `NAME = value`, statements that run when the module loads"
    f" and the {GUARD}"
)


CONSTANT_OPERATORS: dict[type[ast.AST], Callable[..., object]] = {
    ast.Add: operator.add,
    ast.Sub: operator.sub,
    ast.Mult: operator.mul,
    ast.Div: operator.truediv,
    ast.FloorDiv: operator.floordiv,
    ast.Mod: operator.mod,
    ast.BitAnd: operator.and_,
    ast.BitOr: operator.or_,
    ast.BitXor: operator.xor,
    ast.LShift: operator.lshift,
    ast.RShift: operator.rshift,
    ast.USub: operator.neg,
    ast.UAdd: operator.pos,
    ast.Invert: operator.invert,
    ast.Not: operator.not_,
}
CONSTANT_PARTS = (*LITERAL_PARTS, ast.Name, *CONSTANT_OPERATORS)


class NegativeLiterals(Transformer):
    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.expr:
        self.generic_visit(node)
        value = node.operand.value if isinstance(node.operand, ast.Constant) else None
        if isinstance(node.op, ast.USub) and type(value) in (int, float):
            assert isinstance(value, int | float)
            return placed(ast.Constant(-value), node)
        return node


DESCRIBED = (ast.ClassDef, ast.FunctionDef, ast.AsyncFunctionDef)


def binds(tree: ast.AST, name: str) -> bool:
    return any(
        (isinstance(n, ast.arg) and n.arg == name)
        or (is_store(n) and n.id == name)
        or (isinstance(n, DESCRIBED) and n.name == name)
        for n in walk(tree)
    )


class ModuleConstants(Transformer):
    def __init__(self, tree: ast.Module, libraries: Libraries) -> None:
        self.tree = tree
        self.libraries = libraries
        self.within: list[ast.FunctionDef] = []
        self.used: list[tuple[str, ast.Attribute]] = []

    def read_in(self, stmt: ast.stmt) -> list[tuple[str, ast.Attribute]]:
        self.used = []
        self.visit(stmt)
        return self.used

    def visit_FunctionDef(self, node: ast.FunctionDef) -> ast.FunctionDef:
        self.within.append(node)
        self.generic_visit(node)
        self.within.pop()
        return node

    def shadowed(self, root: str) -> bool:
        tops = [n for n in self.tree.body if not isinstance(n, DESCRIBED) or n.name == root]
        return any(binds(node, root) for node in (*self.within, *tops))

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        path = dotted_name(node) if isinstance(node.ctx, ast.Load) else None
        value = None if path is None else self.libraries.constants.get(path)
        if path is None or value is None or self.shadowed(path.partition(".")[0]):
            self.generic_visit(node)
            return node
        self.used.append((path, node))
        return placed(ast.Constant(value), node)


def undefined(node: ast.AST, name: str, code: Code, message: str) -> CompileError:
    if name == "bytearray":
        advice = "change a `list[int]` and call `bytes(items)`, or build a new `bytes`"
        return error_at(node, Code.UNSUPPORTED_SYNTAX, BYTEARRAY, help_only(advice))
    if name in REFUSED_BUILTINS:
        reason, advice = REFUSED_BUILTINS[name]
        return error_at(node, Code.UNSUPPORTED_SYNTAX, reason, help_only(advice))
    return error_at(node, code, message)


def drop_docstrings(tree: ast.Module) -> None:
    for node in walk(tree):
        if isinstance(node, DESCRIBED) and is_docstring(node.body[0]):
            vars(node)[DOCSTRING] = ast.get_docstring(node, clean=False)
            node.body = node.body[1:] or [placed(ast.Pass(), node.body[0])]


def validate(
    tree: ast.Module, errors: Diagnostics, libraries: Libraries, executable: bool = True, serves: bool = False
) -> Module:
    constants = ModuleConstants(tree, libraries)
    reads = [constants.read_in(node) for node in tree.body]
    NegativeLiterals().visit(tree)
    for node in tree.body:
        with errors.within():
            validate_text(node)
    module = Module(
        [],
        [],
        {},
        executable=executable,
        shared=settle_classes(tree, errors),
        rebound=declared_globals(tree),
        libraries=libraries,
    )
    names: set[str] = set()
    drop_docstrings(tree)
    separate_targets(tree)
    module.thrown = lower_exception_classes(tree, libraries.exceptions, executable, errors)
    for position, node in enumerate(tree.body):
        with errors.within():
            names |= top_level_item(node, module, errors, position)
    for used in reads:
        unknown = [(path, node) for path, node in used if path.partition(".")[0] not in module.imported]
        for path, node in unknown[:1]:
            errors.record(missing_module(node, path))
    drop_failed(tree, module, errors)
    settle_names(tree, module, names, errors)
    with errors.within():
        required = executable and not serves and any(f.name == "main" for f in module.funcs)
        module.guard = validate_guards(tree, required, libraries.runner)
    checks: list[Callable[[], object]] = [
        partial(validate_exception_names, module, errors),
        partial(validate_async_entry, tree, module),
        partial(settle_exports, tree, module),
        partial(validate_nested_imports, tree, libraries, errors),
        partial(validate_type_names, module, errors),
    ]
    for check in checks:
        with errors.within():
            check()
    check_statements(tree, names, module, errors)
    module.postponed = "annotations" in names
    if not module.postponed and not serves:
        validate_annotation_order(tree, errors)
    validate_order(tree, module.values, module.setup, errors)
    bind_protocols(tree, module, errors)
    drop_failed(tree, module, errors)
    if module.setup:
        module.funcs.append(module_value_function([node for _, node in module.setup]))
    return module


def check_statements(tree: ast.Module, names: set[str], module: Module, errors: Diagnostics) -> None:
    for node in tree.body:
        with errors.within():
            validate_imported_names(node, names, module)
        with errors.within():
            GeneratorTypes().visit(node)
    for func in module.funcs:
        with errors.within():
            check_context_imports([func], names)
    for node in walk(tree):
        if isinstance(node, ast.FunctionDef):
            with errors.within():
                validate_generator(node, names)
    for func in [*module.funcs, *methods_of(module.classes)]:
        for node in nested_functions(func):
            with errors.within():
                validate_plain_function(node)


def drop_failed(tree: ast.Module, module: Module, errors: Diagnostics) -> None:
    before = tree.body
    errors.settle(tree)
    module.settle(errors)
    places = {node: position for position, node in enumerate(tree.body)}
    module.setup = [(places[before[p]], node) for p, node in module.setup if before[p] in places]


def settle_names(tree: ast.Module, module: Module, names: set[str], errors: Diagnostics) -> None:
    known = len(errors.found)
    module.brought = module.libraries.scoped & names
    for library in module.libraries.known:
        if library.settle is not None:
            with errors.within():
                library.settle(tree, library.name in module.imported, module.brought)
    if len(errors.found) > known:
        drop_failed(tree, module, errors)
        names &= {alias.name for node in tree.body if isinstance(node, ast.ImportFrom) for alias in node.names}
        settle_names(tree, module, names, errors)


def first_statement(tree: ast.Module, skipped: Callable[[ast.stmt], bool]) -> int:
    rest = [node for node in tree.body if not skipped(node) and not inside_library(node)]
    return (
        min([rest[0].lineno, *(d.lineno for d in getattr(rest[0], "decorator_list", []))]) if rest else end_line(tree)
    )


def is_future_import(node: ast.stmt) -> bool:
    return isinstance(node, ast.ImportFrom) and node.module == "__future__"


def future_fix() -> Fix:
    return Fix(FUTURE_HELP, Applicability.SAFE, (), (("__future__", "annotations"),))


def import_line(tree: ast.Module) -> int:
    return first_statement(tree, lambda node: is_docstring(node) or is_future_import(node))


def standing_modules(libraries: Libraries) -> tuple[str, ...]:
    return (*CORE_MODULES, *libraries.standing)


def top_level_item(node: ast.stmt, module: Module, errors: Diagnostics, position: int) -> set[str]:
    if isinstance(node, ast.ImportFrom) and is_allowed_import(node, module.libraries):
        return {a.name for a in node.names}
    if isinstance(node, ast.Import | ast.ImportFrom) and imported(node) not in standing_modules(module.libraries):
        raise unavailable_import(node, errors.text_at(node), module.libraries)
    if not is_main_guard(node):
        top_level(node, module, position)
    return set()


SETUP_STATEMENTS = (
    ast.If,
    ast.For,
    ast.While,
    ast.With,
    ast.Try,
    ast.Match,
    ast.Expr,
    ast.AugAssign,
    ast.Assert,
    ast.Delete,
    ast.Raise,
    ast.Pass,
)


def declared_globals(tree: ast.Module) -> set[str]:
    named = global_names(walk(tree))
    loading = [n for n in tree.body if isinstance(n, SETUP_STATEMENTS)]
    steps = [n for top in loading for n in walk(top) if isinstance(n, ast.AugAssign)]
    return named | {n.target.id for n in steps if isinstance(n.target, ast.Name)}


def is_setup(node: ast.stmt) -> bool:
    return stores_part(node) if isinstance(node, ast.Assign) else isinstance(node, SETUP_STATEMENTS)


def top_level(node: ast.stmt, module: Module, position: int) -> None:
    named = constant(node)
    if declares_type(node, module):
        return
    if isinstance(node, ast.Assign) and named is not None and calls_type_var(named[1].value):
        validate_type_var(node, named[0], module)
    elif declares_exports(node) and named is not None:
        module.exports = export_names(node, named[1].value, module.exports)
    elif named is not None and (handle := handle_of(named[1].value, module.libraries)) is not None:
        declare_handle(node, *named, handle, module)
    elif named is not None and (builds_value(named[1].value, module) or named[0] in module.rebound):
        declare_value(node, named[0], named[1], module.constants, module.values)
        module.setup.append((position, module.values[named[0]]))
    elif named is not None:
        validate_constant(node, named[0], named[1], module)
    elif isinstance(node, ast.ClassDef):
        declare_class(node, module)
    elif isinstance(node, ast.FunctionDef):
        validate_plain_function(node)
        module.funcs.append(node)
    elif imported(node) in standing_modules(module.libraries):
        module.imported.add(str(imported(node)))
        module.module_names |= {i.local for i in imported_by(stands_for(node))}
    else:
        top_level_statement(node, module, position)


def declare_several(node: ast.Assign, module: Module) -> None:
    for name in built_names(node):
        declare_value(node, name, Constant(node.value, None), module.constants, module.values)


def top_level_statement(node: ast.stmt, module: Module, position: int) -> None:
    if isinstance(node, ast.Assign) and built_names(node):
        declare_several(node, module)
    elif not is_setup(node):
        raise error_at(node, Code.INVALID_TOP_LEVEL, TOP_LEVEL_SHAPE)
    if not is_docstring(node):
        module.setup.append((position, node))


def handle_of(value: ast.expr, libraries: Libraries) -> Handle | None:
    path = dotted_name(value.func) if isinstance(value, ast.Call) else None
    return None if path is None else libraries.handles.get(path)


def missing_module(node: ast.AST, path: str) -> CompileError:
    root = path.partition(".")[0]
    return error_at(node, Code.MISSING_IMPORT, f"`{path}` is used without `import {root}`", import_fix(root))


def declare_handle(node: ast.stmt, name: str, value: Constant, handle: Handle, module: Module) -> None:
    call = value.value
    assert isinstance(call, ast.Call)
    path = str(dotted_name(call.func))
    if path.partition(".")[0] not in module.imported:
        raise missing_module(call.func, path)
    if name in module.constants or name in module.values or name in module.handles or name in module.definitions():
        raise already_named(node, name, handle.kind)
    if value.annotation is not None and dotted_name(value.annotation) != handle.annotation:
        message = f"a {handle.kind} is annotated `{handle.annotation}` or not at all"
        raise error_at(value.annotation, Code.INVALID_CONSTANT, message)
    module.handles[name] = handle.read(call, module.executable)


def declares_type(node: ast.stmt, module: Module) -> bool:
    alias, made = declared_alias(node), new_type_call(node)
    value = constant(node)
    if alias is None and value is not None and isinstance(node, ast.Assign):
        alias = (value[0], value[1].value, False) if is_type_form(value[1].value, module.known_types()) else None
    found = alias or made
    if found is None:
        return False
    name = found[0]
    if name in module.type_names() or name in module.constants:
        raise already_named(node, name, "type")
    if alias is not None:
        validate_alias(node, *alias, module)
    elif made is not None:
        validate_new_type(*made, module)
    return True


def validate_alias(node: ast.stmt, name: str, value: ast.expr, generic: bool, module: Module) -> None:
    variables = [n for n in walk(value) if named(n, module.type_vars)]
    if generic or variables:
        raise error_at(
            variables[0] if variables else node,
            Code.INVALID_GENERIC,
            f"`{name}` would be a generic alias, which typethon does not support yet",
            help_only("write the type out where it is used"),
        )
    module.aliases[name] = value


def validate_new_type(name: str, call: ast.Call, module: Module) -> None:
    if len(call.args) != 2 or call.keywords or string_literal(call.args[0]) != name:
        raise error_at(
            call,
            Code.INVALID_TYPE_FORM,
            f'`NewType` takes the name of the variable and its base type, as `{name} = NewType("{name}", int)`',
        )
    module.new_types[name] = call


def validate_type_names(module: Module, errors: Diagnostics) -> None:
    taken = module.definitions() | set(module.constants) | set(module.bases())
    for name, value in {**module.aliases, **module.new_types}.items():
        if name in taken:
            errors.record(already_named(value, name, "type"))
            forget_names((module.aliases, module.new_types), {name})


def calls_type_var(value: ast.expr) -> bool:
    return isinstance(value, ast.Call) and isinstance(value.func, ast.Name) and value.func.id == "TypeVar"


def validate_type_var(node: ast.Assign, name: str, module: Module) -> None:
    value = node.value
    assert isinstance(value, ast.Call)
    if name in module.definitions() or name in module.constants:
        raise already_named(node, name, "type variable")
    if len(value.args) > 1 or any(k.arg != "bound" for k in value.keywords):
        raise error_at(
            value,
            Code.INVALID_GENERIC,
            "a type variable takes its name and a `bound`; constraints and variance are not supported yet",
            help_only(f'write `{name} = TypeVar("{name}")`'),
        )
    if value.keywords and type_var_bound(node) is None:
        raise error_at(value.keywords[0].value, Code.INVALID_GENERIC, "a `bound` names a class, as `bound=Shape`")
    if not value.args or string_literal(value.args[0]) != name:
        raise error_at(
            value,
            Code.INVALID_GENERIC,
            "`TypeVar` takes the name of the variable it is assigned to, as mypy asks",
            Fix(f'name it "{name}"', Applicability.SAFE, (replaced(value, f'TypeVar("{name}")'),)),
        )
    module.type_vars[name] = node


def type_var_bound(node: ast.Assign) -> str | None:
    value = node.value
    assert isinstance(value, ast.Call)
    if not value.keywords:
        return None
    bound = unquoted(value.keywords[0].value)
    return bound.id if isinstance(bound, ast.Name) else None


def is_generic(node: ast.FunctionDef, type_vars: Container[str]) -> bool:
    names = set().union(*(type_names(arg.annotation) for arg in every_arg(node)))
    return any(name in type_vars or name in ABSTRACT for name in names)


def bind_protocols(tree: ast.Module, module: Module, errors: Diagnostics) -> None:
    markers = module.markers
    if not markers.protocols:
        return
    owners = [c for c in module.classes if c.name not in markers.protocols]
    for func in [*module.funcs, *methods_of(owners)]:
        protocol_parameters(func, markers.protocols, module.type_vars)
    for use in protocol_misuse(tree, markers.protocols):
        with errors.within():
            raise error_at(
                use,
                Code.INVALID_TYPE_FORM,
                f"`{use.id}` is a protocol: it is the type of a parameter, or a base that says a class fits it",
                help_only("for a list of mixed classes, write an abstract base class and subclass it"),
            )


def declare_class(node: ast.ClassDef, module: Module) -> None:
    try:
        if any(named_base(base) in module.refused for base in node.bases):
            raise CompileError()
        top_class(node, module)
    except CompileError:
        module.refused.add(node.name)
        raise


def top_class(node: ast.ClassDef, module: Module) -> None:
    if is_enum(node) or is_record(node):
        if node.name in module.definitions():
            raise already_named(node, node.name, "enum" if is_enum(node) else "NamedTuple")
        if is_enum(node):
            module.enums[node.name] = validate_enum(node)
        else:
            module.records[node.name] = validate_record(node)
        return
    protocol = erase_markers(node, {c.name: c for c in module.classes}, module.markers)
    refuse_class_arguments(node)
    if takes_type_variables(node):
        validate_generic_class(node, module)
        plain_class(node, module, protocol)
    elif node.bases and not subclass(node, module):
        validate_exception(node, module.bases())
        module.exceptions.append(node)
    else:
        if node.bases:
            validate_base(node, module)
        plain_class(node, module, protocol)


def plain_class(node: ast.ClassDef, module: Module, protocol: bool) -> None:
    validate_class(node, protocol)
    validate_class_constants(node, module)
    module.classes.append(node)


def validate_base(node: ast.ClassDef, module: Module) -> None:
    validate_mixins(node, {c.name for c in module.classes} - set(module.generic_classes))
    base = node.bases[0]
    name = base_name(node)
    if name not in module.generic_classes:
        return
    if not isinstance(base, ast.Subscript):
        raise error_at(
            base,
            Code.INVALID_CLASS_DEFINITION,
            f"`{name}` is generic, so a class extends one of its copies, as `{name}[int]` or `{name}[T]`",
        )
    parts = type_arguments(base, module.generic_classes[name])
    found = [n.id for part in parts for n in walk(unquoted(part)) if isinstance(n, ast.Name)]
    params = tuple(dict.fromkeys(n for n in found if n in module.type_vars))
    if params:
        module.generic_classes[node.name] = params


def validate_generic_class(node: ast.ClassDef, module: Module) -> None:
    extended = [b for b in node.bases if named_base(b) in module.generic_classes]
    if extended:
        raise error_at(
            extended[0],
            Code.INVALID_CLASS_DEFINITION,
            f"a class that extends `{source_text(extended[0])}` is generic in the type variables it names, "
            "so it lists no `Generic[...]`",
        )
    if len(node.bases) != 1:
        raise error_at(
            node,
            Code.INVALID_CLASS_DEFINITION,
            "a generic class has the one base `Generic[...]`; it cannot extend another class yet",
        )
    names: list[str] = []
    for param in generic_params(node.bases[0]) or []:
        if not isinstance(param, ast.Name) or param.id not in module.type_vars or param.id in names:
            raise error_at(
                param,
                Code.INVALID_GENERIC,
                "`Generic[...]` lists type variables made with `TypeVar`, each once",
            )
        names.append(param.id)
    module.generic_classes[node.name] = tuple(names)


def settle_exports(tree: ast.Module, module: Module) -> None:
    if module.executable:
        module.exports = None
        return
    validate_exports(tree, module.exports or [], {*module.definitions(), *module.bases(), *module.constants})


def annotations(tree: ast.AST) -> list[ast.expr]:
    found = type_annotations(tree)
    for node in walk(tree):
        if isinstance(node, ast.AnnAssign) and is_field_call(node.value):
            found.append(node.value)
        if isinstance(node, ast.FunctionDef | ast.ClassDef):
            found += node.decorator_list
        if isinstance(node, ast.ClassDef):
            found += node.bases
    return found


def missing_import(node: ast.AST, module: str, name: str) -> CompileError:
    return error_at(node, Code.MISSING_IMPORT, f"`{name}` is used without an import", import_fix(module, name))


def written_in(stmt: ast.stmt, part: ast.expr) -> bool:
    decorators = [d.lineno for d in getattr(stmt, "decorator_list", [])]
    first, last = min([stmt.lineno, *decorators]), stmt.end_lineno or stmt.lineno
    return first <= part.lineno <= last and getattr(stmt, "file", None) == getattr(part, "file", None)


def validate_imported_names(stmt: ast.stmt, names: set[str], module: Module) -> None:
    used = [n for n in walk(stmt) if isinstance(n, ast.Name) and n.id in module.libraries.homes]
    apart = [*module.aliases.values(), *module.new_types.values(), *module.markers.erased]
    spelled = [*annotations(stmt), *(part for part in apart if written_in(stmt, part)), *used]
    check_imported_names(spelled, names, module.libraries.homes)


def check_imported_names(spelled: list[ast.expr], names: set[str], given: Mapping[str, str]) -> None:
    homes = {**IMPORTED_NAMES, **given}
    for part in (n for e in spelled for n in walk(e)):
        if isinstance(part, ast.Name) and part.id in homes and part.id not in names:
            raise missing_import(part, homes[part.id], part.id)


def check_context_imports(funcs: list[ast.FunctionDef], names: set[str]) -> None:
    for func in funcs:
        for check, word in ((is_context_manager, "contextmanager"), (is_async_context_manager, "asynccontextmanager")):
            if check(func) and word not in names:
                raise missing_import(func.decorator_list[0], "contextlib", word)


def is_callable(annotation: ast.expr | None) -> TypeGuard[ast.Subscript]:
    return isinstance(annotation, ast.Subscript) and named(annotation.value, ("Callable",))


def eager_annotations(node: ast.stmt) -> list[ast.expr]:
    if isinstance(node, ast.ClassDef):
        return [e for item in node.body for e in eager_annotations(item)]
    if isinstance(node, ast.FunctionDef):
        return [e for e in annotations(node.args) if e is not None] + ([node.returns] if node.returns else [])
    return [node.annotation] if isinstance(node, ast.AnnAssign) else []


def validate_annotation_order(tree: ast.Module, errors: Diagnostics, file: int | None = None) -> None:
    later = {node.name for node in tree.body if isinstance(node, ast.ClassDef)}
    for node in tree.body:
        parts = [] if node.lineno < 1 else [n for e in eager_annotations(node) for n in walk(e)]
        for part in [part for part in parts if named(part, later)][:1]:
            message = f"`{part.id}` is not defined yet where CPython evaluates this annotation"
            errors.record(error_at(part, Code.FORWARD_REFERENCE, message, future_fix()), file=file)
        if isinstance(node, ast.ClassDef):
            later.discard(node.name)


def validate_text(tree: ast.stmt) -> None:
    for node in walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and not utf8(node.value):
            raise error_at(node, Code.INVALID_SYNTAX, "a string cannot hold a lone surrogate; strings are UTF-8")


def utf8(text: str) -> bool:
    try:
        text.encode()
    except UnicodeEncodeError:
        return False
    return True


def validate_constant(node: ast.stmt, name: str, value: Constant, module: Module) -> None:
    constants = module.constants
    if name in constants or name in module.values:
        raise error_at(
            node, Code.NAME_CONFLICT, f"`{name}` is already a module constant", help_only("bind each constant once")
        )
    validate_constant_value(value, {*constants, *module.new_types}, "a module constant")
    constants[name] = value


def validate_constant_value(
    value: Constant,
    known: Container[str],
    what: str,
    earlier: str = "earlier module constants",
    enums: Mapping[str, Enumeration] | None = None,
) -> None:
    none = next((part for part in walk(value.value) if is_none(part)), None)
    if none is not None:
        raise error_at(none, Code.INVALID_CONSTANT, f"{what} cannot be None")
    validate_constant_shape(value.value, known, what, earlier, enums)


def validate_class_constants(node: ast.ClassDef, module: Module) -> None:
    known = {*module.constants, *module.new_types}
    taken = {f.name for f in methods_of([node])} | {field_name(i) for i in node.body if is_field(i)}
    for _, item, name, value in attributes_of(node):
        if name in taken:
            raise error_at(item, Code.NAME_CONFLICT, f"`{node.name}` already has `{name}`")
        validate_constant_value(value, known, "a class constant", "constants defined earlier", module.enums)
        known.add(name)
        taken.add(name)


def is_frozen_call(e: ast.expr) -> TypeGuard[ast.Call]:
    return calls_builtin(e, "frozenset") and not e.keywords and len(e.args) <= 1


def held_constants(value: ast.expr, wrappers: Container[str]) -> list[ast.expr] | None:
    wraps = isinstance(value, ast.Call) and named(value.func, wrappers) and len(value.args) == 1 and not value.keywords
    if wraps or is_frozen_call(value):
        assert isinstance(value, ast.Call)
        return [item for arg in value.args for item in display_items(arg) or [arg]]
    return None


def builds_value(value: ast.expr, module: Module) -> bool:
    if any(map(is_none, walk(value))):
        return True
    items = held_constants(value, module.new_types)
    if items is not None:
        return any(builds_value(item, module) for item in items)
    return builds_at_start(value, CONSTANT_PARTS, module.values)


def member_parts(value: ast.expr, enums: Mapping[str, Enumeration]) -> set[ast.AST]:
    found: set[ast.AST] = set()
    for e in walk(value):
        if isinstance(e, ast.Attribute) and named(e.value, enums):
            enum = enums[e.value.id].node
            if order_of(e) <= (order_of(enum)[0], enum.end_lineno or 0):
                raise error_at(
                    e,
                    Code.FORWARD_REFERENCE,
                    f"CPython reads `{source_text(e)}` here before the enum `{e.value.id}` is defined",
                    help_only(f"define `{e.value.id}` above it"),
                )
            found |= {e, e.value}
    return found


def validate_constant_shape(
    value: ast.expr,
    known: Container[str],
    what: str,
    earlier: str = "earlier module constants",
    enums: Mapping[str, Enumeration] | None = None,
) -> None:
    items = held_constants(value, known)
    if items is not None:
        for item in items:
            validate_constant_shape(item, known, what, earlier, enums)
        return
    members = member_parts(value, enums or {})
    for part in [part for part in walk(value) if part not in members]:
        unknown = isinstance(part, ast.expr) and free_name(part, known)
        operator = getattr(part, "op", None)
        if not isinstance(part, CONSTANT_PARTS) or unknown or (operator and type(operator) not in CONSTANT_OPERATORS):
            raise error_at(
                part,
                Code.INVALID_CONSTANT,
                f"{what} is built from literals, operators, tuples and {earlier}",
            )


def subclass(node: ast.ClassDef, module: Module) -> bool:
    return named_base(node.bases[0]) in {c.name for c in module.classes}


def caught(handler: ast.ExceptHandler) -> list[str]:
    if handler.type is None:
        raise error_at(
            handler,
            Code.INVALID_EXCEPT,
            "a bare `except:` names no exception",
            Fix(
                "catch `Exception`, as CPython's bare `except:` also catches `KeyboardInterrupt`",
                Applicability.UNSAFE,
                (inserted(handler.lineno, " Exception", handler.col_offset + len("except")),),
            ),
        )
    names = caught_classes(handler)
    for n in names:
        if not isinstance(n, ast.Name):
            raise error_at(
                n,
                Code.INVALID_EXCEPT,
                "`except` takes an exception class or a tuple of them, as in `except (KeyError, IndexError):`",
            )
    return plain_names(names)


def validate_exception_names(module: Module, errors: Diagnostics) -> None:
    taken = module.definitions() | set(module.constants) | set(module.values)
    for node in module.exceptions:
        if node.name in taken:
            errors.record(already_named(node, node.name, "exception"))


def raised(s: ast.Raise) -> tuple[str, ast.expr | None]:
    assert s.exc is not None
    call = s.exc if isinstance(s.exc, ast.Call) else None
    name = call.func if call is not None else s.exc
    if not isinstance(name, ast.Name) or (call is not None and call.keywords):
        raise error_at(
            s.exc,
            Code.INVALID_RAISE,
            "`raise` takes an exception class or one call of it, as in `raise ValueError(message)`",
        )
    args = call.args if call is not None else []
    if len(args) > 1:
        raise error_at(args[1], Code.INVALID_RAISE, "an exception takes at most one argument, its message")
    return name.id, args[0] if args else None


def collected(e: Comprehension) -> ast.expr:
    if isinstance(e, ast.DictComp):
        return placed(ast.Tuple([e.key, e.value], ast.Load()), e.key)
    return e.elt


def frozen_displays(root: ast.AST) -> set[ast.Set]:
    return {n for n in walk(root) if isinstance(n, ast.Set) and len(n.elts) >= 3 and all(map(folded, n.elts))}


def validate_async_entry(tree: ast.Module, module: Module) -> None:
    guard, runner = next((n for n in tree.body if is_main_guard(n)), None), module.libraries.runner
    module.async_entry = guard is not None and any(
        isinstance(s, ast.Expr) and run_target(s.value, runner) is not None for s in guard.body
    )
    home = runner.rpartition(".")[0]
    if module.async_entry and home not in module.imported:
        message = f"`{runner}` is used without `import {home}`"
        raise error_at(guard or tree, Code.MISSING_IMPORT, message, import_fix(home))


def nested_functions(func: ast.FunctionDef) -> list[ast.FunctionDef]:
    return [n for n in walk(func) if isinstance(n, ast.FunctionDef) and n is not func]


def validate_plain_function(node: ast.FunctionDef) -> None:
    if node.decorator_list and not (is_context_manager(node) or is_async_context_manager(node)):
        raise error_at(node, Code.UNSUPPORTED_SYNTAX, "function decorators are not supported")
    validate_function(node, inferring=not node.decorator_list)


def stored_roots(targets: list[ast.expr]) -> set[str]:
    return {root.id for t in targets if isinstance(root := access_path(t)[0], ast.Name)}


def index_names(targets: list[ast.expr]) -> set[str]:
    subscripts = [n for t in targets for n in walk(t) if isinstance(n, ast.Subscript)]
    return {n.id for sub in subscripts for n in walk(sub.slice) if isinstance(n, ast.Name)}

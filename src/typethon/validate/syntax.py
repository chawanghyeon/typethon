import ast
import sys
from collections.abc import Callable
from functools import partial

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, already_named, error_at, import_fix, inside_library
from typethon.middle.library import Handle, Libraries
from typethon.syntax.astutil import placed, stands_for
from typethon.syntax.declarations import defines
from typethon.syntax.expressions import access_path, dotted_name
from typethon.syntax.imports import imported_by
from typethon.syntax.new_nodes import loaded
from typethon.syntax.scopes import Comprehension, global_names
from typethon.syntax.statements import is_docstring, stores_part
from typethon.syntax.walk import Transformer, walk
from typethon.validate.annotation_names import check_context_imports, validate_annotation_order, validate_imported_names
from typethon.validate.class_kinds import declare_class
from typethon.validate.class_shape import (
    DOCSTRING,
    Constant,
    constant,
    is_async_context_manager,
    is_context_manager,
    methods_of,
    validate_function,
)
from typethon.validate.constant_shape import builds_value, validate_constant
from typethon.validate.entry_guard import GUARD, is_main_guard, run_target, validate_guards
from typethon.validate.exception_classes import lower_exception_classes
from typethon.validate.exports import declares_exports, export_names, validate_exports
from typethon.validate.generator_types import GeneratorTypes, validate_generator
from typethon.validate.imports import (
    ALLOWED_IMPORTS,
    CORE_MODULES,
    end_line,
    imported,
    is_allowed_import,
    unavailable_import,
    validate_nested_imports,
)
from typethon.validate.library_constants import DESCRIBED, ModuleConstants
from typethon.validate.module import Module
from typethon.validate.module_values import (
    built_names,
    declare_value,
    folded,
    module_value_function,
    separate_targets,
    validate_order,
)
from typethon.validate.raised_names import validate_exception_names
from typethon.validate.shared_attributes import settle_classes
from typethon.validate.type_names import (
    bind_protocols,
    calls_type_var,
    declares_type,
    validate_type_names,
    validate_type_var,
)

if sys.version_info >= (3, 12):
    ALLOWED_IMPORTS.add(("typing", "override"))
TOP_LEVEL_SHAPE = (
    "the top level holds def, class, imports, `NAME = value`, statements that run when the module loads"
    f" and the {GUARD}"
)


class OneSpelling(Transformer):
    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        self.generic_visit(node)
        if node.attr != "__class__" or not isinstance(node.ctx, ast.Load):
            return node
        return placed(ast.Call(loaded("type", node), [node.value], []), node)

    def visit_UnaryOp(self, node: ast.UnaryOp) -> ast.expr:
        self.generic_visit(node)
        value = node.operand.value if isinstance(node.operand, ast.Constant) else None
        if isinstance(node.op, ast.USub) and type(value) in (int, float):
            assert isinstance(value, int | float)
            return placed(ast.Constant(-value), node)
        return node


def drop_docstrings(tree: ast.Module) -> None:
    for node in walk(tree):
        if isinstance(node, DESCRIBED) and is_docstring(node.body[0]):
            vars(node)[DOCSTRING] = ast.get_docstring(node, clean=False)
            node.body = node.body[1:] or [placed(ast.Pass(), node.body[0])]
        if isinstance(node, ast.ClassDef):
            node.body = [item for item in node.body if not is_docstring(item)] or node.body


def validate(
    tree: ast.Module, errors: Diagnostics, libraries: Libraries, executable: bool = True, serves: bool = False
) -> Module:
    constants = ModuleConstants(tree, libraries)
    reads = [constants.read_in(node) for node in tree.body]
    OneSpelling().visit(tree)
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
    drop_docstrings(tree)
    separate_targets(tree)
    module.thrown = lower_exception_classes(tree, libraries.exceptions, executable, errors)
    names, left = register(tree, tree.body, module, errors)
    for used in reads:
        unknown = [(path, node) for path, node in used if path.partition(".")[0] not in module.imported]
        for path, node in unknown[:1]:
            errors.record(missing_module(node, path))
    drop_failed(tree, module, errors)
    if left:
        module.refused.clear()
        again = [node for node in tree.body if node in left]
        failed = register(tree, again, module, errors)[1]
        errors.refused.update(node.name for node in failed if defines(node))
        drop_failed(tree, module, errors)
        module.in_order(tree.body)
    settle_names(tree, module, names, errors)
    with errors.within():
        required = executable and not serves and any(f.name == "main" for f in module.funcs)
        module.guard = validate_guards(tree, required, libraries.runner, errors)
    checks: list[Callable[[], object]] = [
        partial(validate_exception_names, module, errors),
        partial(validate_async_entry, tree, module),
        partial(settle_exports, tree, module, errors.gone),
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


def register(
    tree: ast.Module, nodes: list[ast.stmt], module: Module, errors: Diagnostics
) -> tuple[set[str], list[ast.stmt]]:
    names: set[str] = set()
    left = list(nodes)
    for position, node in enumerate(tree.body):
        if node in nodes:
            with errors.within():
                names |= top_level_item(node, module, errors, position)
                left.remove(node)
    return names, left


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


def settle_exports(tree: ast.Module, module: Module, gone: set[str]) -> None:
    if module.executable:
        module.exports = None
        return
    validate_exports(tree, module.exports or [], {*module.definitions(), *module.bases(), *module.constants, *gone})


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

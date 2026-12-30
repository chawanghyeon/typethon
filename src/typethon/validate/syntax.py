import ast
import sys
from collections.abc import Callable
from functools import partial

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import CompileError, Diagnostics, error_at, help_only, import_fix, inside_library
from typethon.middle.library import Expansion, Libraries
from typethon.middle.types import GROUPS
from typethon.syntax.astutil import is_looped, placed, source_text, stands_for
from typethon.syntax.declarations import defines
from typethon.syntax.expressions import access_path
from typethon.syntax.imports import imported_by
from typethon.syntax.names import attributes_in, texts_in
from typethon.syntax.scopes import Comprehension, global_names
from typethon.syntax.statements import DOCSTRING, is_docstring, stores_part
from typethon.syntax.walk import check_items, walk
from typethon.validate.annotation_names import (
    check_context_imports,
    validate_annotation_order,
    validate_field_reads,
    validate_imported_names,
)
from typethon.validate.class_kinds import declare_class
from typethon.validate.class_shape import (
    Constant,
    constant,
    is_async_context_manager,
    is_context_manager,
    methods_of,
    validate_function,
)
from typethon.validate.constant_shape import builds_value, fold_float_texts, validate_constant
from typethon.validate.default_values import keep_default_values
from typethon.validate.entry_guard import GUARD, is_main_guard, run_target, validate_guards
from typethon.validate.exception_classes import lower_exception_classes
from typethon.validate.exports import declares_exports, export_names, validate_exports
from typethon.validate.generator_types import GeneratorTypes, validate_generator, yield_returned_items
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
from typethon.validate.spellings import OneSpelling, check_supers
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


def drop_docstrings(tree: ast.Module) -> None:
    for node in walk(tree):
        if isinstance(node, DESCRIBED) and is_docstring(node.body[0]):
            vars(node)[DOCSTRING] = ast.get_docstring(node, clean=False)
            node.body = node.body[1:] or [placed(ast.Pass(), node.body[0])]
        if isinstance(node, ast.ClassDef):
            node.body = [item for item in node.body if not is_docstring(item)] or node.body


def validate(tree: ast.Module, given: Expansion, serves: bool) -> Module:
    errors, libraries, executable = given.errors, given.libraries, given.executable
    constants = ModuleConstants(tree, libraries)
    reads = [constants.read_in(node) for node in tree.body]
    fold_float_texts(tree)
    check_items(tree, check_supers, errors)
    OneSpelling(tree).visit(tree)
    yield_returned_items(tree)
    for node in tree.body:
        with errors.within():
            validate_text(node)
    keep_default_values(tree, errors, libraries.origins)
    module = Module(
        [],
        [],
        {},
        executable=executable,
        shared=settle_classes(tree, errors),
        rebound=declared_globals(tree),
        mentioned=attributes_in(tree) | texts_in([tree]),
        libraries=libraries,
    )
    drop_docstrings(tree)
    separate_targets(tree)
    known = {name: bases for name, bases in libraries.exceptions.items() if name not in GROUPS}
    module.thrown = lower_exception_classes(tree, known, errors)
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
        module.guard = validate_guards(tree, required, errors)
    checks: list[Callable[[], object]] = [
        partial(validate_exception_names, module, errors),
        partial(validate_async_entry, tree, module),
        partial(settle_exports, tree, module, errors.gone | given.held_by_python.keys()),
        partial(validate_nested_imports, tree, libraries, errors),
        partial(validate_type_names, module, errors),
    ]
    for check in checks:
        with errors.within():
            check()
    check_statements(tree, names, module, errors)
    module.postponed = "annotations" in names
    if not module.postponed and not serves:
        validate_annotation_order(errors.tops[-1].text, errors)
    validate_field_reads(tree, errors)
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
                module.brought = module.libraries.scoped & names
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
                validate_generator(tree, node, names)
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
        raise unavailable_import(node, errors, module.libraries)
    if not is_main_guard(node):
        top_level(node, module, position, errors.text_at(node))
    return set()


SETUP_STATEMENTS = (
    ast.If,
    ast.For,
    ast.While,
    ast.With,
    ast.Try,
    ast.TryStar,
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


def top_level(node: ast.stmt, module: Module, position: int, source: str) -> None:
    named = constant(node)
    if declares_type(node, module):
        return
    if isinstance(node, ast.Assign) and named is not None and calls_type_var(named[1].value):
        validate_type_var(node, named[0], module)
    elif declares_exports(node) and named is not None:
        declare_exports(node, named[1].value, module)
    elif named is not None and (builds_value(named[1].value, module) or named[0] in module.rebound):
        declare_value(node, named[0], named[1], module.constants, module.values)
        module.setup.append((position, module.values[named[0]]))
    elif named is not None:
        validate_constant(node, named[0], named[1], module, source)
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


def declare_exports(node: ast.stmt, value: ast.expr, module: Module) -> None:
    file = vars(node).get("file")
    module.listings[file] = export_names(node, value, module.listings.get(file))
    module.asked |= {*module.listings[file]} if node.lineno else set()
    module.exports = list(dict.fromkeys(name for names in module.listings.values() for name in names))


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


def missing_module(node: ast.AST, path: str) -> CompileError:
    root = path.partition(".")[0]
    return error_at(node, Code.MISSING_IMPORT, f"`{path}` is used without `import {root}`", import_fix(root))


def settle_exports(tree: ast.Module, module: Module, gone: set[str]) -> None:
    if module.executable:
        module.exports = None
        return
    known = {*module.definitions(), *module.bases(), *module.constants, *gone}
    if module.exports is not None:
        module.exports = [name for name in module.exports if name in known or name in module.asked]
    validate_exports(tree, module.exports or [], known)


NO_SURROGATE = (
    "leave out a test that looks for one, as no `str` here holds one and the test is always False; "
    "in a text, write the replacement character `\\ufffd`"
)


def validate_text(tree: ast.stmt) -> None:
    for node in walk(tree):
        if isinstance(node, ast.Constant) and isinstance(node.value, str) and not utf8(node.value):
            message = "a string cannot hold a lone surrogate; strings are UTF-8"
            raise error_at(node, Code.INVALID_SYNTAX, message, help_only(NO_SURROGATE))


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


def written_constants(e: ast.Set) -> bool:
    written = stands_for(e)
    least = 1 if is_looped(e) else 3
    return isinstance(written, ast.Set) and len(written.elts) >= least and all(map(folded, written.elts))


def frozen_displays(root: ast.AST) -> set[ast.Set]:
    return {n for n in walk(root) if isinstance(n, ast.Set) and written_constants(n)}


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


def unknown_decorator(node: ast.FunctionDef) -> CompileError:
    mark = node.decorator_list[0]
    message = f"typethon does not know the decorator `{source_text(mark)}`"
    return error_at(mark, Code.UNRESOLVED_REFERENCE, message)


def validate_plain_function(node: ast.FunctionDef) -> None:
    if node.decorator_list and not (is_context_manager(node) or is_async_context_manager(node)):
        raise unknown_decorator(node)
    validate_function(node)


def stored_roots(targets: list[ast.expr]) -> set[str]:
    return {root.id for t in targets if isinstance(root := access_path(t)[0], ast.Name)}


def index_names(targets: list[ast.expr]) -> set[str]:
    subscripts = [n for t in targets for n in walk(t) if isinstance(n, ast.Subscript)]
    return {n.id for sub in subscripts for n in walk(sub.slice) if isinstance(n, ast.Name)}

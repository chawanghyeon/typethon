import ast
import keyword
import os
import platform
import re
import shlex
import subprocess
import sys
import sysconfig
import threading
from collections.abc import Callable
from contextlib import suppress
from dataclasses import replace
from functools import partial
from importlib.machinery import EXTENSION_SUFFIXES
from pathlib import Path
from typing import TypeVar

from typethon.codegen.bundle_extension import bundle_source, loader_source
from typethon.codegen.bundle_stubs import bundle_stubs
from typethon.codegen.callables import boxed_closures
from typethon.codegen.emit_program import generate
from typethon.codegen.exports import Crossing, exported, note_kept_defaults
from typethon.codegen.extension import extension_source
from typethon.codegen.headers import CProgram
from typethon.codegen.module_uses import leaving, value_types
from typethon.codegen.python_shells import check_shells
from typethon.codegen.stub import stub_source
from typethon.codegen.unlisted import check_unlisted
from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    FILE_START,
    CompileError,
    Diagnostics,
    InternalError,
    StartOver,
    UsageError,
    error_in,
    restore,
    written_names_only,
)
from typethon.expand.body_defaults import write_body_defaults
from typethon.expand.chosen_callees import write_chosen_calls
from typethon.expand.decorators import expand_decorators
from typethon.expand.enum_lower import lower_enums
from typethon.expand.flag_lower import lower_flags
from typethon.expand.library_definitions import include_library
from typethon.expand.module_names import expand_module_names
from typethon.expand.open_modes import write_open_modes
from typethon.expand.quoted_annotations import unquote_annotations
from typethon.expand.record_lower import lower_records
from typethon.expand.shadowed_imports import name_imports_apart
from typethon.expand.tracebacks import read_tracebacks
from typethon.expand.type_aliases import expand_type_aliases
from typethon.expand.typed_dicts import lower_typed_dicts
from typethon.expand.unreached import check_unreached
from typethon.expand.unused import drop_unused
from typethon.items import Items
from typethon.libraries.registry import LIBRARIES
from typethon.lowering.keywords import lower_keywords
from typethon.lowering.lower import functions, lower_module
from typethon.lowering.stores import Stores
from typethon.lowering.unpacking import reads_among
from typethon.lowering.walks import walk_parameters
from typethon.manifest import EXTENSION, c_compiler, missing_library
from typethon.middle.bundle import ModuleFile
from typethon.middle.library import Expansion, Phase
from typethon.middle.program import Fresh, Program
from typethon.mir.body import Body, show_body
from typethon.mir.build import build as build_mir
from typethon.mir.check_bodies import check_borrows
from typethon.mir.copies import implicit_copies
from typethon.mir.drops import elaborate_drops
from typethon.mir.endings import order_endings
from typethon.mir.module_starts import split_start
from typethon.mir.ranges import remove_proved_checks
from typethon.mir.snapshots import copy_read_values
from typethon.mir.stack_checks import keep_stack_checks_of_recursion
from typethon.mir.summaries import Summaries
from typethon.objects import objects_of, store
from typethon.resolve.constant_arguments import fold_constant_arguments
from typethon.resolve.project import Joined, Origin, Project, module_origin, restored_c
from typethon.resolve.refused import check_with_python
from typethon.resolve.resolve import resolve_module
from typethon.syntax.astutil import CoroutineNodes
from typethon.syntax.contracts import take_result_contracts
from typethon.syntax.declarations import definition_names
from typethon.syntax.statements import class_docs
from typethon.syntax.walk import walk
from typethon.typeck.check import check_types
from typethon.units import units_of
from typethon.validate.class_shape import write_classes_alike
from typethon.validate.exports import declares_exports
from typethon.validate.function_rules import check_function_rules, check_global_order
from typethon.validate.nested_classes import hoist_nested_classes, holds_lifted
from typethon.validate.syntax import validate

STACK_BYTES = 1 << 30
RECURSION_LIMIT = 200_000
T = TypeVar("T")

C_FLAGS = ["-std=c11", "-O3", "-ffp-contract=off", "-fno-math-errno", "-Wall", "-Wextra"]
C_FLAGS += ["-Wno-unused", "-Wno-unused-parameter", "-Wno-uninitialized"]
C_FLAGS += ["-Werror=incompatible-pointer-types", "-Werror=int-conversion"]
RELEASE_FLAGS = ["-fwrapv"]
SANITIZE_FLAGS = [
    "-fsanitize=address,undefined,float-cast-overflow",
    "-fno-sanitize-recover=all",
    "-fno-omit-frame-pointer",
    "-g",
]


def deep(stage: Callable[[], T]) -> T:
    results: list[T] = []
    errors: list[Exception] = []

    def run() -> None:
        try:
            results.append(stage())
        except RecursionError:
            errors.append(error_in(FILE_START, Code.LIMIT_EXCEEDED, "the program nests too deeply to compile"))
        except Exception as e:
            errors.append(e)

    old_stack, old_limit = threading.stack_size(STACK_BYTES), sys.getrecursionlimit()
    sys.setrecursionlimit(RECURSION_LIMIT)
    try:
        worker = threading.Thread(target=run)
        worker.start()
        worker.join()
    finally:
        threading.stack_size(old_stack)
        sys.setrecursionlimit(old_limit)
    if errors:
        raise errors[0]
    return results[0]


def whole(source: str, origin: Origin | None) -> ast.Module:
    return Project(source, origin, LIBRARIES).joined(Diagnostics()).tree


def serves(source: str, origin: Origin | None = None) -> bool:
    return deep(lambda: LIBRARIES.serves(whole(source, origin)))


def commands(source: str, origin: Origin | None = None) -> bool:
    return deep(lambda: LIBRARIES.commands(whole(source, origin)))


def expand(tree: ast.Module, given: Expansion) -> None:
    errors = given.errors
    unquote_annotations(tree)
    name_imports_apart(tree, errors, LIBRARIES)
    read_tracebacks(tree, errors)
    write_open_modes(tree)
    LIBRARIES.run(Phase.WRITTEN, tree, given)
    expand_module_names(tree, errors, LIBRARIES)
    expand_type_aliases(tree, errors, LIBRARIES)
    check_unreached(tree, errors)
    write_body_defaults(tree, errors)
    literal_calls = LIBRARIES.literal_calls(tree)
    if literal_calls is not None:
        fold_constant_arguments(tree, literal_calls)
    LIBRARIES.run(Phase.NAMED, tree, given)
    expand_decorators(tree, errors, LIBRARIES.wrapper_marks)
    write_chosen_calls(tree)
    LIBRARIES.run(Phase.DECORATED, tree, given)
    include_library(tree, errors, LIBRARIES, given.executable)
    LIBRARIES.run(Phase.INCLUDED, tree, given)
    hoist_nested_classes(tree, errors, holds_lifted)
    lower_flags(tree, given)
    LIBRARIES.run(Phase.FLAGS, tree, given)
    lower_enums(tree, errors)
    lower_records(tree, errors)
    LIBRARIES.run(Phase.ENUMS, tree, given)
    given.typed_dicts = lower_typed_dicts(tree, errors, LIBRARIES.unchanging)
    LIBRARIES.run(Phase.TYPED_DICTS, tree, given)
    LIBRARIES.run(Phase.PROGRAMS, tree, given)
    CoroutineNodes().visit(tree)
    LIBRARIES.run(Phase.MODELS, tree, given)
    drop_unused(tree, given.called, LIBRARIES.chosen_by_type)
    lower_keywords(tree)


def stages(joined: Joined, errors: Diagnostics, project: Project) -> Program:
    executable = project.executable
    tree, given = joined.tree, Expansion(errors, LIBRARIES, executable, project.runs, joined.renames)
    errors.woven, written = False, definition_names(walk(tree))
    check_global_order(tree, errors)
    if executable and any(map(declares_exports, tree.body)):
        for unlisted in joined.unlisted:
            errors.record(unlisted)
    take_result_contracts(tree)
    write_classes_alike(tree)
    expand(tree, given)
    serving = LIBRARIES.starter(given.kept) is not None
    docs = {**class_docs(tree), "": ast.get_docstring(tree, clean=False)}
    module = validate(tree, given, serving)
    module.makers, module.called = given.makers, given.called
    module.typed_dicts = given.typed_dicts
    check_function_rules(module, errors)
    fresh = Fresh()
    stores = Stores(fresh, reads_among(module.classes))
    for func in functions(module):
        with errors.within():
            stores.settle(func.body)
            walk_parameters(func, fresh)
    module.settle(errors)
    errors.keep_bodies()
    lowered = lower_module(module, fresh, errors)
    lifted = [f.node for f in lowered.lifted.values()]
    resolved = resolve_module([*functions(module), *lifted], fresh, errors)
    prog = check_types(module, lowered, resolved, fresh, errors)
    prog.written, prog.docs, prog.files = written, docs, errors.tops
    prog.kept = dict(given.kept)
    prog.serves, prog.guard, prog.imported = serving, module.guard, not executable
    prog.stored, prog.held_by_python = stores.found, given.held_by_python
    classes = {*prog.classes, *prog.exceptions, *prog.records, *prog.enums}
    shown = {name: named_in_python(text) for name, text in errors.shown.items() if name in classes}
    written = {name: text for name, text in joined.renames.items() if name in classes} | shown
    copies = {name: name.partition("[")[0] for name in prog.classes if "[" in name}
    named = {name: joined.renames.get(of) or errors.shown.get(of) for name, of in copies.items()}
    prog.class_names = {name: named_in_python(text) for name, text in named.items() if text is not None} | written
    prog.renames, prog.unfolded, prog.bundle = joined.renames, joined.unfolded, joined.bundle
    if prog.exports is not None:
        prog.bundle = joined.bundle.offering(prog.exports)
    given_names = {name: text for name, text in errors.shown.items() if "." in text} | errors.sources
    given_names |= {name: f"{module}.{name}" for name, module in LIBRARIES.error_homes.items()}
    known = {*prog.exceptions, *(base for name in prog.exceptions for base in prog.exceptions.bases_of(name))}
    prog.sources = {name: text for name, text in given_names.items() if name in known}
    LIBRARIES.finish(prog, given)
    return prog


def named_in_python(text: str) -> str:
    return text if text in LIBRARIES.whole_names else text.rpartition(".")[2]


def unfolded(project: Project, errors: Diagnostics) -> Joined:
    joined = project.joined(errors)
    if project.executable:
        joined.unfolded = LIBRARIES.unfold(joined.tree, joined.renames)
    return joined


def front_end(project: Project, errors: Diagnostics) -> Program:
    errors.homes.update(LIBRARIES.homes)
    errors.origins.update(LIBRARIES.origins)
    errors.modules = LIBRARIES.standing
    joined = unfolded(project, errors)
    errors.served = LIBRARIES.serves(joined.tree)
    items = Items(joined.tree, errors)
    errors.keeper = items
    while True:
        before = items.failures()
        try:
            prog = stages(joined, errors, project)
            items.forget_follow_ups()
            return prog
        except CompileError as e:
            errors.record(e)
            with suppress(StartOver):
                errors.drop_failed()
        except StartOver:
            pass
        if items.failures() == before:
            raise errors.failure()
        joined = unfolded(project, errors)
        joined.tree.body = items.rest(joined.tree.body)


def accepted(project: Project) -> tuple[Program, list[Body], Summaries]:
    errors = Diagnostics()
    with written_names_only(project.text):
        prog = front_end(project, errors)
        failed = errors.broken | errors.hurt
        split_start(prog, failed)
        whole = prog.with_definitions()
        bodies = build_mir(whole, failed)
        implicit_copies(bodies, whole.fields())
        summaries = check_borrows(bodies, whole, errors)
        bodies = [body for body in bodies if body.name in prog.funcs]
        if project.executable and not errors.found:
            order_endings(prog, bodies, summaries, errors)
        if not project.executable and not errors.found:
            note_kept_defaults(prog, value_types(bodies))
            crossing = Crossing(prog, exported(prog), errors, boxed_closures(bodies))
            check_unlisted(prog, bodies, crossing, errors)
            if not errors.found:
                check_shells(prog, crossing, errors, LIBRARIES.pure)
        if not errors.found:
            check_with_python(errors)
        errors.finish()
    return prog, bodies, summaries


def lower(source: str, executable: bool = True, origin: Origin | None = None) -> tuple[Program, list[Body]]:
    prog, bodies, summaries = accepted(Project(source, origin, LIBRARIES, executable))
    if executable:
        keep_stack_checks_of_recursion(bodies, summaries)
    remove_proved_checks(bodies, summaries)
    if not executable:
        copy_read_values(prog, bodies, leaving(LIBRARIES, prog.hosted))
    elaborate_drops(bodies, prog.fields())
    return prog, bodies


def check(source: str, origin: Origin | None = None) -> Program:
    return deep(lambda: accepted(Project(source, origin, LIBRARIES, runs=False)))[0]


def check_module(source: str, origin: Origin | None = None) -> Program:
    prog, bodies = deep(lambda: lower(source, executable=False, origin=module_origin(origin, "module")))
    deep(lambda: extension_source(prog, bodies, "module", LIBRARIES))
    return prog


def mir(source: str, origin: Origin | None = None) -> str:
    def shown() -> str:
        bodies, renames = checked_mir(source, origin)
        return restore("\n\n".join(show_body(body) for body in bodies) + "\n", renames)

    return deep(shown)


def checked_mir(source: str, origin: Origin | None = None) -> tuple[list[Body], dict[str, str]]:
    errors = Diagnostics()
    with written_names_only(source):
        prog = front_end(Project(source, origin, LIBRARIES), errors)
        errors.finish()
    failed = errors.broken | errors.hurt
    split_start(prog, failed)
    return build_mir(prog, failed), prog.renames


def named_as_written(made: CProgram, renames: dict[str, str]) -> CProgram:
    return replace(made, text=restored_c(made.text, renames))


def to_c(source: str, origin: Origin | None = None) -> CProgram:
    def generated() -> CProgram:
        prog, bodies = lower(source, origin=origin)
        return named_as_written(generate(prog, bodies, LIBRARIES), prog.renames)

    return deep(generated)


NO_COMPILER = (
    "install one, as `xcode-select --install` does on macOS and `apt install gcc` on Ubuntu, or name yours in `CC`"
)
NO_LIBRARY = "install it, as `apt install libsqlite3-dev zlib1g-dev` does on Debian and Ubuntu"


def run_compiler(command: list[str], c_path: Path, text: str | None = None) -> None:
    try:
        result = subprocess.run(command, check=False, capture_output=True, input=text, text=True)
    except OSError as e:
        raise UsageError(f"the C compiler `{command[0]}` cannot run: {e.strerror}; {NO_COMPILER}") from e
    missing = missing_library(result.stderr) if result.returncode != 0 else None
    if missing is not None:
        raise UsageError(f"the C compiler does not find {missing!r}: {NO_LIBRARY}")
    if result.returncode != 0:
        raise InternalError(f"the C compiler rejected {c_path}:\n{result.stderr}")


def compile_command(flags: list[str]) -> list[str]:
    return [*c_compiler(), *flags, *shlex.split(os.environ.get("CFLAGS", ""))]


def compile_c(code: CProgram, c_path: Path, flags: list[str], out: Path) -> Path:
    c_path.write_text(code.text)
    run_compiler([*compile_command(flags), str(c_path), "-o", str(out), "-lm", *code.link], c_path)
    return c_path


LINKING = ("-shared", "-undefined", "dynamic_lookup")


def compile_units(code: CProgram, c_path: Path, flags: list[str], out: Path) -> Path:
    if not code.written:
        return compile_c(code, c_path, flags, out)
    c_path.write_text(code.text)
    command, units = compile_command(flags), units_of(code)
    alone = [flag for flag in command if flag not in LINKING]
    with store() as folder:
        compiled = partial(run_compiler, c_path=c_path)
        objects = objects_of(units.values(), [*alone, "-fvisibility=hidden", "-c"], folder, compiled)
        run_compiler([*command, *map(str, objects), "-o", str(out), "-lm", *code.link], c_path)
    return c_path


def build(
    source: str, out: Path, sanitize: bool = False, count_allocs: bool = False, origin: Origin | None = None
) -> Path:
    made = compile_c if sanitize else compile_units
    return made(to_c(source, origin), executable_paths(out)[0], executable_flags(sanitize, count_allocs), out)


def executable_flags(sanitize: bool, count_allocs: bool) -> list[str]:
    checks = SANITIZE_FLAGS if sanitize else RELEASE_FLAGS
    return [*C_FLAGS, *checks, *(["-DTT_COUNT_ALLOCS"] if count_allocs else [])]


def executable_paths(out: Path) -> list[Path]:
    return [out.with_suffix(".c"), out]


def extension_paths(out: Path) -> list[Path]:
    stem = out.name.split(".")[0]
    return [out.with_name(f"{stem}.c"), out.with_name(f"{stem}.pyi"), out]


MACOS_MINIMUM = (10, 13)


def macos_target() -> tuple[int, int]:
    target = sysconfig.get_config_var("MACOSX_DEPLOYMENT_TARGET")
    given = [int(part) for part in f"{target}.0".split(".")[:2]]
    major, minor = max((given[0], given[1]), (11, 0) if platform.machine() == "arm64" else MACOS_MINIMUM)
    return (major, minor) if major < 11 else (major, 0)


def imported_as(out: Path) -> str:
    suffixes = sorted((s for s in EXTENSION_SUFFIXES if out.name.endswith(s)), key=len, reverse=True)
    return out.name.removesuffix(suffixes[0]) if suffixes else out.name.split(".")[0]


def module_name(out: Path, name: str | None) -> str:
    parts = name.split(".") if name else [imported_as(out)]
    for part in parts:
        if not (part.isascii() and part.isidentifier()) or keyword.iskeyword(part):
            suggested = re.sub(r"[^A-Za-z0-9_]", "_", part)
            suggested = f"_{suggested}" if suggested[:1].isdigit() else suggested
            suggested = f"{suggested}_" if keyword.iskeyword(suggested) else suggested
            raise UsageError(
                f"`{part}` cannot name a module: Python imports a module by an identifier, such as `{suggested}`"
            )
    return name or parts[0]


def extension_code(source: str, name: str, origin: Origin | None = None) -> tuple[CProgram, str]:
    prog, bodies = deep(lambda: lower(source, executable=False, origin=module_origin(origin, name)))
    code = named_as_written(deep(lambda: extension_source(prog, bodies, name, LIBRARIES)), prog.renames)
    return code, restore(stub_source(prog), prog.renames)


def check_alone(file: ModuleFile, origin: Origin) -> None:
    path = origin.root.joinpath(*file.name.split(".")).with_suffix(".py")
    check_module(path.read_text(), replace(origin, path=path, name=file.name, label=file.label, listed=()))


def bundle_code(name: str, origin: Origin) -> tuple[CProgram, dict[str, str]]:
    source = "".join(f"import {listed}\n" for listed in origin.listed)
    prog, bodies = deep(lambda: lower(source, executable=False, origin=origin))
    if prog.bundle.cyclic:
        for file in prog.bundle.listed:
            check_alone(file, origin)
    code = named_as_written(deep(lambda: bundle_source(prog, bodies, name, LIBRARIES)), prog.renames)
    return code, bundle_stubs(prog)


def extension_flags() -> list[str]:
    darwin = sys.platform == "darwin"
    link = ["-undefined", "dynamic_lookup", "-mmacosx-version-min={}.{}".format(*macos_target())] if darwin else []
    return [*C_FLAGS, *RELEASE_FLAGS, "-fPIC", "-shared", *link, f"-I{sysconfig.get_paths()['include']}"]


def build_extension(source: str, out: Path, name: str | None = None, origin: Origin | None = None) -> Path:
    name = module_name(out, name)
    c_path, stub, _ = extension_paths(out)
    code, stub_text = extension_code(source, name, origin)
    stub.write_text(stub_text)
    return compile_units(code, c_path, extension_flags(), out)


def target_of(folder: Path, name: str) -> Path:
    target = folder.joinpath(*name.split("."))
    target = target.with_name(target.name + EXTENSION)
    target.parent.mkdir(parents=True, exist_ok=True)
    return target


def build_bundle(folder: Path, name: str, origin: Origin) -> Path:
    code, stubs = bundle_code(name, origin)
    for module, stub in stubs.items():
        target = target_of(folder, module)
        c_path, stub_path, _ = extension_paths(target)
        stub_path.write_text(stub)
        compile_c(loader_source(name, module), c_path, extension_flags(), target)
    target = target_of(folder, name)
    return compile_units(code, extension_paths(target)[0], extension_flags(), target)

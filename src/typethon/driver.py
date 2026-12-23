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
from importlib.machinery import EXTENSION_SUFFIXES
from pathlib import Path
from typing import TypeVar

from typethon.codegen.emit_program import generate
from typethon.codegen.extension import extension_source
from typethon.codegen.stub import stub_source
from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    FILE_START,
    CompileError,
    Diagnostics,
    InternalError,
    UsageError,
    error_in,
    restore,
    written_names_only,
)
from typethon.expand.decorators import expand_decorators
from typethon.expand.enum_lower import lower_enums
from typethon.expand.flag_lower import lower_flags
from typethon.expand.module_names import expand_module_names
from typethon.expand.typed_dicts import lower_typed_dicts
from typethon.items import Items
from typethon.libraries.anyio.forms import lower_anyio
from typethon.libraries.argparse.lower import lower_argparse
from typethon.libraries.asyncio.shared_locals import share_locals
from typethon.libraries.asyncio.sync import collect_sync
from typethon.libraries.auth.hashing import expand_imports
from typethon.libraries.auth.imports import lower_auth
from typethon.libraries.contextlib.forms import lower_context_forms
from typethon.libraries.csv.forms import lower_csv
from typethon.libraries.dataclasses.asdict import lower_asdict
from typethon.libraries.dataclasses.functions import lower_dataclass_functions
from typethon.libraries.fastapi.collect import collect_web, finds_app
from typethon.libraries.fastapi.constant_arguments import fold_constant_arguments
from typethon.libraries.fastapi.dataclasses import routed_dataclasses
from typethon.libraries.fastapi.origin import lower_origins
from typethon.libraries.fastapi.params import unit_of
from typethon.libraries.fastapi.testclient import drop_tests
from typethon.libraries.functools.ordering import lower_total_ordering
from typethon.libraries.http.client import collect_http
from typethon.libraries.json.crossing import crossing
from typethon.libraries.json.forms import lower_json
from typethon.libraries.os.forms import lower_os
from typethon.libraries.pathlib.forms import lower_paths
from typethon.libraries.pydantic.email_prelude import lower_emails
from typethon.libraries.pydantic.finish import check_schema_names, finish_models
from typethon.libraries.pydantic.imports import refuse_typed_dicts, unalias_pydantic
from typethon.libraries.pydantic.rewrite import lower_models
from typethon.libraries.pydantic.schemas import fill_schemas
from typethon.libraries.pydantic.url_prelude import lower_urls
from typethon.libraries.random.objects import lower_random
from typethon.libraries.re.module import lower_re
from typethon.libraries.registry import LIBRARIES
from typethon.libraries.signal.forms import lower_signals
from typethon.libraries.sqlite3.forms import collect_sqlite
from typethon.libraries.sqlmodel.lower import lower_sqlmodel
from typethon.libraries.struct.forms import lower_struct
from typethon.lowering.keywords import lower_keywords
from typethon.lowering.lower import functions, lower_module
from typethon.lowering.stores import Stores
from typethon.lowering.unpacking import reads_among
from typethon.lowering.walks import walk_parameters
from typethon.middle.modes import Modes
from typethon.middle.program import Fresh, Program
from typethon.middle.typed_keys import TypedDecl
from typethon.mir.body import Body, show_body
from typethon.mir.build import build as build_mir
from typethon.mir.check_bodies import check_borrows
from typethon.mir.copies import implicit_copies
from typethon.mir.drops import elaborate_drops
from typethon.mir.ranges import remove_proved_checks
from typethon.resolve.project import Joined, Origin, Reading, join, module_origin, parse, restored_c
from typethon.resolve.resolve import resolve_module
from typethon.stdlib.library import include_library
from typethon.syntax.astutil import CoroutineNodes, definition_names
from typethon.syntax.contracts import take_result_contracts
from typethon.syntax.walk import walk
from typethon.typeck.check import check_types
from typethon.validate.function_rules import check_function_rules
from typethon.validate.syntax import (
    validate,
)

STACK_BYTES = 1 << 30
RECURSION_LIMIT = 200_000
T = TypeVar("T")

C_FLAGS = ["-std=c11", "-O3", "-ffp-contract=off", "-fno-math-errno", "-Wall", "-Wextra"]
C_FLAGS += ["-Wno-unused", "-Wno-unused-parameter", "-Wno-uninitialized"]
RELEASE_FLAGS = ["-fwrapv"]
SANITIZE_FLAGS = ["-fsanitize=address,undefined", "-fno-sanitize-recover=all", "-fno-omit-frame-pointer", "-g"]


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


def is_app(tree: ast.Module) -> bool:
    return finds_app(tree, unit_of(tree))


def serves(source: str, origin: Origin | None = None) -> bool:
    return is_app(join(parse(source), source, origin, Reading(Diagnostics(), is_app)).tree)


def library_stages(tree: ast.Module, errors: Diagnostics, executable: bool) -> bool:
    if is_app(tree):
        drop_tests(tree)
    unalias_pydantic(tree, errors)
    expand_module_names(tree, errors, LIBRARIES)
    fold_constant_arguments(tree)
    routed_dataclasses(tree, errors)
    expand_decorators(tree, errors)
    lower_context_forms(tree)
    lower_anyio(tree)
    lower_struct(tree, errors)
    lower_paths(tree)
    lower_csv(tree, errors)
    lower_total_ordering(tree)
    lower_argparse(tree, errors)
    lower_random(tree, errors)
    lower_os(tree, errors)
    lower_signals(tree, errors)
    http = collect_http(tree, errors, executable)
    include_library(tree, errors, LIBRARIES, executable)
    expand_imports(tree)
    return http


def typed_dicts(tree: ast.Module, errors: Diagnostics) -> dict[str, TypedDecl]:
    decls = lower_typed_dicts(tree, errors)
    refuse_typed_dicts(tree, decls, errors)
    errors.abort_if_errors()
    return decls


def stages(joined: Joined, gone: set[str], errors: Diagnostics, executable: bool, modes: Modes) -> Program:
    tree = joined.tree
    take_result_contracts(tree)
    http = library_stages(tree, errors, executable)
    lower_origins(tree, errors)
    tokens = lower_auth(tree, errors)
    lower_flags(tree)
    lower_dataclass_functions(tree, errors)
    lower_enums(tree, errors)
    regexes = lower_re(tree, errors)
    lower_urls(tree, errors)
    collect_sync(tree, errors)
    decls = typed_dicts(tree, errors)
    emails = lower_emails(tree)
    share_locals(tree, errors)
    lower_sqlmodel(tree, errors)
    sqlite = collect_sqlite(tree, errors, executable)
    web = collect_web(tree, errors, LIBRARIES, joined.renames)
    CoroutineNodes().visit(tree)
    models = lower_models(tree, errors, web is not None and any(s.flags.exclude_unset for s in web.specs))
    uses_asdict = lower_asdict(tree, errors)
    lower_json(tree, errors, web is not None or models.uses_json or uses_asdict or tokens or http)
    lower_keywords(tree)
    module = validate(tree, errors, LIBRARIES, executable, web is not None)
    module.gone = gone
    module.model_names = set(models.decls)
    module.typed_dicts = decls
    check_function_rules(module, errors)
    module.modes = modes
    fresh = Fresh()
    stores = Stores(fresh, reads_among(module.classes))
    for func in functions(module):
        stores.settle(func.body)
        walk_parameters(func, fresh)
    lowered = lower_module(module, fresh, errors)
    lifted = [f.node for f in lowered.lifted.values()]
    resolved = resolve_module([*functions(module), *lifted], fresh, errors)
    prog = check_types(module, lowered, resolved, fresh, errors)
    prog.kept = {name: found for name, found in (("fastapi", web), ("sqlite3", sqlite), ("re", regexes)) if found}
    finish_models(prog, models, emails, errors)
    fill_schemas(prog, errors)
    prog.serves = web is not None
    prog.stored = stores.found
    crossing(prog).drops_defaults |= web is not None and any(s.flags.exclude_defaults for s in web.specs)
    classes = {*prog.classes, *prog.exceptions}
    shown = {name: text.rpartition(".")[2] for name, text in errors.shown.items() if name in classes}
    prog.class_names = shown
    prog.renames = joined.renames
    if web is not None:
        check_schema_names(prog, errors)
    return prog


def front_end(
    source: str,
    errors: Diagnostics,
    executable: bool = True,
    modes: Modes | None = None,
    origin: Origin | None = None,
) -> Program:
    modes = modes or Modes()
    errors.homes.update(LIBRARIES.homes)
    errors.origins.update(LIBRARIES.origins)
    errors.modules = LIBRARIES.standing
    known, items, dropped = modes.size, None, set[int]()
    while True:
        errors.restart()
        joined = join(parse(source), source, origin, Reading(errors, is_app, executable))
        items = items or Items(joined.tree)
        joined.tree.body = [node for i, node in enumerate(joined.tree.body) if i not in dropped]
        written = definition_names(walk(joined.tree))
        try:
            prog = stages(joined, items.gone(dropped), errors, executable, modes)
            prog.written = written
            errors.forget(items.follow_ups(errors.localized(), dropped))
            return prog
        except CompileError as e:
            errors.record(e)
            errors.forget(items.follow_ups(errors.localized(), dropped))
            found = errors.since_restart()
            more = items.doomed(found, dropped, errors.refused) if modes.size == known else None
            if more is None:
                raise errors.failure() from None
            dropped = more


def checked_bodies(
    source: str, executable: bool, modes: Modes, origin: Origin | None = None
) -> tuple[Program, list[Body], Diagnostics]:
    errors, known = Diagnostics(), modes.size
    try:
        prog = front_end(source, errors, executable, modes, origin)
    except CompileError:
        if modes.size == known:
            raise
        return checked_bodies(source, executable, modes, origin)
    if modes.size != known:
        return checked_bodies(source, executable, modes, origin)
    bodies = build_mir(prog, errors.broken)
    implicit_copies(bodies, prog.fields())
    wanted = check_borrows(bodies, prog, errors)
    if modes.learn(wanted, prog) or modes.size != known:
        return checked_bodies(source, executable, modes, origin)
    return prog, bodies, errors


def accepted(source: str, executable: bool = True, origin: Origin | None = None) -> tuple[Program, list[Body]]:
    with written_names_only(source):
        prog, bodies, errors = checked_bodies(source, executable, Modes(), origin)
        errors.finish()
    return prog, bodies


def lower(source: str, executable: bool = True, origin: Origin | None = None) -> tuple[Program, list[Body]]:
    prog, bodies = accepted(source, executable, origin)
    remove_proved_checks(bodies, prog.fields())
    elaborate_drops(bodies, prog.fields())
    return prog, bodies


def check(source: str, origin: Origin | None = None) -> Program:
    return deep(lambda: accepted(source, origin=origin))[0]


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
        prog = front_end(source, errors, origin=origin)
        errors.finish()
    return build_mir(prog, errors.broken), prog.renames


def to_c(source: str, origin: Origin | None = None) -> str:
    def generated() -> str:
        prog, bodies = lower(source, origin=origin)
        return restored_c(generate(prog, bodies, LIBRARIES), prog.renames)

    return deep(generated)


def compiler() -> list[str]:
    return shlex.split(os.environ.get("CC") or sysconfig.get_config_var("CC") or "cc")


def compile_c(code: str, c_path: Path, flags: list[str], out: Path) -> Path:
    c_path.write_text(code)
    given = shlex.split(os.environ.get("CFLAGS", ""))
    needs = {"-lsqlite3": "#include <sqlite3.h>", "-lz": "#include <zlib.h>", "-ldl": "#include <dlfcn.h>"}
    libraries = ["-lm", *(flag for flag, include in needs.items() if include in code)]
    command = [*compiler(), *flags, *given, str(c_path), "-o", str(out), *libraries]
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        raise InternalError(f"the C compiler rejected {c_path}:\n{result.stderr}")
    return c_path


def build(
    source: str, out: Path, sanitize: bool = False, count_allocs: bool = False, origin: Origin | None = None
) -> Path:
    return compile_c(to_c(source, origin), executable_paths(out)[0], executable_flags(sanitize, count_allocs), out)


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


def extension_code(source: str, name: str, origin: Origin | None = None) -> tuple[str, str]:
    prog, bodies = deep(lambda: lower(source, executable=False, origin=module_origin(origin, name)))
    code = restored_c(deep(lambda: extension_source(prog, bodies, name, LIBRARIES)), prog.renames)
    return code, restore(stub_source(prog), prog.renames)


def extension_flags() -> list[str]:
    darwin = sys.platform == "darwin"
    link = ["-undefined", "dynamic_lookup", "-mmacosx-version-min={}.{}".format(*macos_target())] if darwin else []
    return [*C_FLAGS, *RELEASE_FLAGS, "-fPIC", "-shared", *link, f"-I{sysconfig.get_paths()['include']}"]


def build_extension(source: str, out: Path, name: str | None = None, origin: Origin | None = None) -> Path:
    name = module_name(out, name)
    c_path, stub, _ = extension_paths(out)
    code, stub_text = extension_code(source, name, origin)
    stub.write_text(stub_text)
    return compile_c(code, c_path, extension_flags(), out)

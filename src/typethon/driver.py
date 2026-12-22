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

from typethon.anyio_forms import lower_anyio
from typethon.argparse_lower import lower_argparse
from typethon.astutil import CoroutineNodes
from typethon.auth_imports import lower_auth
from typethon.borrowck import check_borrows
from typethon.build import build as build_mir
from typethon.check import check_types
from typethon.codes import Code
from typethon.context_forms import lower_context_forms
from typethon.copies import implicit_copies
from typethon.dataclass_funcs import lower_dataclass_functions
from typethon.dataclass_tools import lower_asdict
from typethon.decorators import expand_decorators
from typethon.drops import elaborate_drops
from typethon.email_prelude import lower_emails
from typethon.emit_c import generate
from typethon.enum_lower import lower_enums
from typethon.errors import (
    FILE_START,
    CompileError,
    Diagnostics,
    InternalError,
    UsageError,
    error_in,
    restore,
    written_names_only,
)
from typethon.extension import extension_source
from typethon.flag_lower import lower_flags
from typethon.fs_lower import lower_files
from typethon.function_rules import check_function_rules
from typethon.hashing import expand_imports
from typethon.http_client import collect_http
from typethon.items import Items
from typethon.json_value import lower_json
from typethon.keywords import lower_keywords
from typethon.lower import functions, lower_module
from typethon.mir import Body, show_body
from typethon.model_schemas import fill_schemas
from typethon.model_web import check_schema_names, finish_models
from typethon.models import lower_models
from typethon.modes import Modes
from typethon.module_names import expand_module_names
from typethon.program import Fresh, Program
from typethon.project import Joined, Origin, join, module_origin, parse, restored_c
from typethon.pydantic_imports import unalias_pydantic
from typethon.random_objects import lower_random
from typethon.ranges import remove_proved_checks
from typethon.re_module import lower_re
from typethon.resolve import resolve_module
from typethon.shared_locals import share_locals
from typethon.sqlite import collect_sqlite
from typethon.sqlmodel import lower_sqlmodel
from typethon.stdlib import include_library
from typethon.stores import Stores
from typethon.struct_forms import lower_struct
from typethon.stub import stub_source
from typethon.sync import collect_sync
from typethon.syntax import (
    validate,
)
from typethon.total_ordering import lower_total_ordering
from typethon.typed_dicts import lower_typed_dicts
from typethon.url_prelude import lower_urls
from typethon.walks import walk_parameters
from typethon.web import collect_web, finds_app
from typethon.web_dataclasses import routed_dataclasses
from typethon.web_origin import lower_origins
from typethon.web_params import unit_of
from typethon.web_tests import drop_tests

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


def serves(source: str, origin: Origin | None = None) -> bool:
    tree = join(parse(source), source, origin, Diagnostics()).tree
    return finds_app(tree, unit_of(tree))


def library_stages(tree: ast.Module, errors: Diagnostics, executable: bool) -> bool:
    if finds_app(tree, unit_of(tree)):
        drop_tests(tree)
    unalias_pydantic(tree, errors)
    expand_module_names(tree, errors)
    routed_dataclasses(tree, errors)
    expand_decorators(tree, errors)
    lower_context_forms(tree)
    lower_anyio(tree)
    lower_struct(tree, errors)
    lower_files(tree, errors)
    lower_total_ordering(tree)
    lower_argparse(tree, errors)
    lower_random(tree, errors)
    http = collect_http(tree, errors, executable)
    include_library(tree, errors, executable)
    expand_imports(tree)
    return http


def stages(joined: Joined, gone: set[str], errors: Diagnostics, executable: bool, modes: Modes) -> Program:
    tree = joined.tree
    http = library_stages(tree, errors, executable)
    lower_origins(tree, errors)
    tokens = lower_auth(tree, errors)
    lower_flags(tree)
    lower_dataclass_functions(tree, errors)
    lower_enums(tree, errors)
    regexes = lower_re(tree, errors)
    lower_urls(tree, errors)
    collect_sync(tree, errors)
    decls = lower_typed_dicts(tree, errors, modes.keyed)
    emails = lower_emails(tree)
    share_locals(tree, errors)
    lower_sqlmodel(tree, errors)
    sqlite = collect_sqlite(tree, errors, executable)
    web = collect_web(tree, errors, modes.reshaped, joined.renames)
    CoroutineNodes().visit(tree)
    models = lower_models(tree, errors, web is not None and any(s.flags.exclude_unset for s in web.specs))
    uses_asdict = lower_asdict(tree, errors)
    lower_json(tree, errors, web is not None or models.uses_json or uses_asdict or tokens or http)
    lower_keywords(tree)
    modes.add_copies(tree)
    module = validate(tree, errors, executable, web is not None, joined.top)
    module.gone = gone
    module.model_names = set(models.decls)
    module.typed_dicts = decls
    check_function_rules(module, errors)
    module.modes = modes
    fresh = Fresh()
    stores = Stores(fresh, modes.reread - modes.moved)
    for func in functions(module):
        stores.settle(func.body)
        walk_parameters(func, fresh)
    lowered = lower_module(module, fresh, errors)
    lifted = [f.node for f in lowered.lifted.values()]
    resolved = resolve_module([*functions(module), *lifted], fresh, errors)
    prog = check_types(module, lowered, resolved, fresh, errors)
    finish_models(prog, models, errors)
    fill_schemas(prog, errors)
    prog.web = web
    prog.regexes = regexes
    prog.sqlite = sqlite
    prog.email = emails
    prog.drops_defaults |= web is not None and any(s.flags.exclude_defaults for s in web.specs)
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
    known, items, dropped = modes.size, None, set[int]()
    while True:
        errors.restart()
        joined = join(parse(source), source, origin, errors, executable)
        items = items or Items(joined.tree)
        joined.tree.body = [node for i, node in enumerate(joined.tree.body) if i not in dropped]
        try:
            prog = stages(joined, items.gone(dropped), errors, executable, modes)
            errors.forget(items.follow_ups(errors.localized(), dropped))
            return prog
        except CompileError as e:
            errors.record(e)
            errors.forget(items.follow_ups(errors.localized(), dropped))
            more = items.doomed(errors.since_restart(), dropped) if modes.size == known else None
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
    wanted = check_borrows(bodies, prog, errors, modes.shared)
    wanted.failed |= {func.name for func in prog.funcs.values() if func.node in errors.broken}
    if modes.learn(wanted, prog) or modes.size != known:
        return checked_bodies(source, executable, modes, origin)
    return prog, bodies, errors


def lower(source: str, executable: bool = True, origin: Origin | None = None) -> tuple[Program, list[Body]]:
    with written_names_only(source):
        prog, bodies, errors = checked_bodies(source, executable, Modes(), origin)
        errors.finish()
    remove_proved_checks(bodies, prog.fields())
    elaborate_drops(bodies, prog.fields())
    return prog, bodies


def check(source: str, origin: Origin | None = None) -> Program:
    return deep(lambda: lower(source, origin=origin))[0]


def check_module(source: str, origin: Origin | None = None) -> Program:
    prog, bodies = deep(lambda: lower(source, executable=False, origin=module_origin(origin, "module")))
    deep(lambda: extension_source(prog, bodies, "module"))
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
        return restored_c(generate(prog, bodies), prog.renames)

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
    checks = SANITIZE_FLAGS if sanitize else RELEASE_FLAGS
    flags = [*C_FLAGS, *checks, *(["-DTT_COUNT_ALLOCS"] if count_allocs else [])]
    return compile_c(to_c(source, origin), executable_paths(out)[0], flags, out)


def executable_paths(out: Path) -> list[Path]:
    return [out.with_suffix(".c"), out]


def extension_paths(out: Path) -> list[Path]:
    stem = out.name.split(".")[0]
    return [out.with_name(f"{stem}.c"), out.with_name(f"{stem}.pyi"), out]


def macos_target() -> tuple[int, int]:
    target = sysconfig.get_config_var("MACOSX_DEPLOYMENT_TARGET")
    given = [int(part) for part in f"{target}.0".split(".")[:2]]
    major, minor = max((given[0], given[1]), (11, 0) if platform.machine() == "arm64" else (0, 0))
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


def build_extension(source: str, out: Path, name: str | None = None, origin: Origin | None = None) -> Path:
    name = module_name(out, name)
    c_path, stub, _ = extension_paths(out)
    prog, bodies = deep(lambda: lower(source, executable=False, origin=module_origin(origin, name)))
    code = restored_c(deep(lambda: extension_source(prog, bodies, name)), prog.renames)
    stub.write_text(restore(stub_source(prog), prog.renames))
    darwin = sys.platform == "darwin"
    link = ["-undefined", "dynamic_lookup", "-mmacosx-version-min={}.{}".format(*macos_target())] if darwin else []
    flags = [*C_FLAGS, *RELEASE_FLAGS, "-fPIC", "-shared", *link, f"-I{sysconfig.get_paths()['include']}"]
    return compile_c(code, c_path, flags, out)

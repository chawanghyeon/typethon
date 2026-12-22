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

from typethon.astutil import CoroutineNodes, keep_written
from typethon.borrowck import check_borrows
from typethon.build import build as build_mir
from typethon.check import check_types
from typethon.codes import Code
from typethon.copies import implicit_copies
from typethon.drops import elaborate_drops
from typethon.emit_c import generate
from typethon.errors import (
    FILE_START,
    CompileError,
    Diagnostics,
    InternalError,
    UsageError,
    error_in,
    syntax_span,
    written_names_only,
)
from typethon.extension import extension_source
from typethon.fs_lower import lower_files
from typethon.function_rules import check_function_rules
from typethon.hashing import expand_imports
from typethon.json_value import lower_json
from typethon.lower import functions, lower_module
from typethon.mir import Body, show_body
from typethon.model_web import finish_models
from typethon.models import lower_models
from typethon.modes import Modes
from typethon.program import Fresh, Program
from typethon.re_module import lower_re
from typethon.resolve import resolve_module
from typethon.sqlite import collect_sqlite
from typethon.stdlib import include_library
from typethon.stores import Stores
from typethon.stub import stub_source
from typethon.syntax import (
    validate,
)
from typethon.url_prelude import lower_urls
from typethon.web import collect_web, finds_app
from typethon.web_params import unit_of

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


def parse(source: str) -> ast.Module:
    try:
        module = ast.parse(source)
        keep_written(module, ast.parse(source))
        return module
    except SyntaxError as e:
        raise error_in(syntax_span(source, e), Code.INVALID_SYNTAX, e.msg) from None


def serves(source: str) -> bool:
    tree = parse(source)
    return finds_app(tree, unit_of(tree))


def front_end(source: str, errors: Diagnostics, executable: bool = True, modes: Modes | None = None) -> Program:
    tree = parse(source)
    lower_files(tree, errors)
    include_library(tree, errors, executable)
    expand_imports(tree)
    regexes = lower_re(tree, errors)
    lower_urls(tree, errors)
    sqlite = collect_sqlite(tree, errors, executable)
    modes = modes or Modes()
    web = collect_web(tree, errors, modes.reshaped)
    CoroutineNodes().visit(tree)
    models = lower_models(tree, errors, web is not None and any(s.flags.exclude_unset for s in web.specs))
    lower_json(tree, errors, web is not None or models.uses_json)
    modes.add_copies(tree)
    module = validate(tree, errors, executable, web is not None)
    check_function_rules(module, errors)
    module.modes = modes
    fresh = Fresh()
    stores = Stores(fresh, modes.reread - modes.moved)
    for func in functions(module):
        stores.settle(func.body)
    lowered = lower_module(module, fresh, errors)
    lifted = [f.node for f in lowered.lifted.values()]
    resolved = resolve_module([*functions(module), *lifted], fresh, errors)
    prog = check_types(module, lowered, resolved, fresh, errors)
    finish_models(prog, models, errors)
    prog.web = web
    prog.regexes = regexes
    prog.sqlite = sqlite
    prog.drops_defaults |= web is not None and any(s.flags.exclude_defaults for s in web.specs)
    return prog


def checked_bodies(source: str, executable: bool, modes: Modes) -> tuple[Program, list[Body], Diagnostics]:
    errors, known = Diagnostics(), modes.size
    try:
        prog = front_end(source, errors, executable, modes)
    except CompileError:
        if modes.size == known:
            raise
        return checked_bodies(source, executable, modes)
    bodies = build_mir(prog, errors.broken)
    implicit_copies(bodies, prog.fields())
    wanted = check_borrows(bodies, prog, errors, modes.shared)
    wanted.failed |= {func.name for func in prog.funcs.values() if func.node in errors.broken}
    if modes.learn(wanted, prog) or modes.size != known:
        return checked_bodies(source, executable, modes)
    return prog, bodies, errors


def lower(source: str, executable: bool = True) -> tuple[Program, list[Body]]:
    with written_names_only(source):
        prog, bodies, errors = checked_bodies(source, executable, Modes())
        errors.abort_if_errors()
    elaborate_drops(bodies, prog.fields())
    return prog, bodies


def check(source: str) -> Program:
    return deep(lambda: lower(source))[0]


def check_module(source: str) -> Program:
    prog, bodies = deep(lambda: lower(source, executable=False))
    deep(lambda: extension_source(prog, bodies, "module"))
    return prog


def mir(source: str) -> str:
    return deep(lambda: "\n\n".join(show_body(body) for body in checked_mir(source)) + "\n")


def checked_mir(source: str) -> list[Body]:
    errors = Diagnostics()
    with written_names_only(source):
        prog = front_end(source, errors)
        errors.abort_if_errors()
    return build_mir(prog, errors.broken)


def to_c(source: str) -> str:
    return deep(lambda: generate(*lower(source)))


def compiler() -> list[str]:
    return shlex.split(os.environ.get("CC") or sysconfig.get_config_var("CC") or "cc")


def compile_c(code: str, c_path: Path, flags: list[str], out: Path) -> Path:
    c_path.write_text(code)
    given = shlex.split(os.environ.get("CFLAGS", ""))
    libraries = ["-lm", *(["-lsqlite3"] if "#include <sqlite3.h>" in code else [])]
    command = [*compiler(), *flags, *given, str(c_path), "-o", str(out), *libraries]
    result = subprocess.run(command, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        raise InternalError(f"the C compiler rejected {c_path}:\n{result.stderr}")
    return c_path


def build(source: str, out: Path, sanitize: bool = False, count_allocs: bool = False) -> Path:
    checks = SANITIZE_FLAGS if sanitize else RELEASE_FLAGS
    flags = [*C_FLAGS, *checks, *(["-DTT_COUNT_ALLOCS"] if count_allocs else [])]
    return compile_c(to_c(source), executable_paths(out)[0], flags, out)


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


def build_extension(source: str, out: Path, name: str | None = None) -> Path:
    name = module_name(out, name)
    c_path, stub, _ = extension_paths(out)
    prog, bodies = deep(lambda: lower(source, executable=False))
    code = deep(lambda: extension_source(prog, bodies, name))
    stub.write_text(stub_source(prog))
    darwin = sys.platform == "darwin"
    link = ["-undefined", "dynamic_lookup", "-mmacosx-version-min={}.{}".format(*macos_target())] if darwin else []
    flags = [*C_FLAGS, *RELEASE_FLAGS, "-fPIC", "-shared", *link, f"-I{sysconfig.get_paths()['include']}"]
    return compile_c(code, c_path, flags, out)

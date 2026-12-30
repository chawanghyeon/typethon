import importlib.util
import os
import re
import shutil
import subprocess
import sys
import sysconfig
from dataclasses import replace
from pathlib import Path

from support import cache, chosen, grouped
from support.reached import reached

from typethon import driver
from typethon.codegen.emit_func import Literals
from typethon.codegen.emit_program import runtime
from typethon.codegen.headers import CProgram, Included, header
from typethon.codegen.unicode import definitions
from typethon.diagnostics.errors import CompileError
from typethon.libraries.registry import LIBRARIES
from typethon.middle.library import Part
from typethon.resolve.project import Origin

ROOT = Path(__file__).parents[2]
RUNNER = importlib.util.spec_from_file_location("bench_run", ROOT / "bench" / "run.py")
assert RUNNER is not None and RUNNER.loader is not None
BENCH = importlib.util.module_from_spec(RUNNER)
RUNNER.loader.exec_module(BENCH)
BENCHES = [ROOT / "bench" / f"{name}.py" for name, *_ in BENCH.BENCHES]
TIMEOUT = 60
PANIC = {0: 0, 1: 101}
RUN_SETTINGS = ("PYTHONHASHSEED", "TZ", "LANG", "LC_ALL", "LC_CTYPE", "COLUMNS")
RELEASED = driver.executable_flags(sanitize=False, count_allocs=False)
SANITIZED = [*driver.executable_flags(sanitize=True, count_allocs=True), "-O0", "-g0"]
SANITIZED_BUSY = [flag if flag != "-O0" else "-O1" for flag in SANITIZED]
BUSY = frozenset(p.stem for p in BENCHES)
SLOW_HASHES = ("tt_argon2_hash(", "tt_bcrypt_hash(")
SYSTEM_NAMES = "#define _GNU_SOURCE\n#define _XOPEN_SOURCE 700\n#define _DEFAULT_SOURCE\n#define _DARWIN_C_SOURCE\n"
MODULE = f"mod{sysconfig.get_config_var('EXT_SUFFIX')}"
UNBUILT: dict[Path, grouped.Member] = {}
SOURCES: dict[Path, str] = {}
GUARD = '\n\nif __name__ == "__main__":\n    main()\n'


def origin_of(path: Path) -> Origin:
    return Origin(path, path.resolve().parent, label=path.name, prefix=Path())


def version(path: Path) -> tuple[int, ...]:
    return tuple(map(int, path.name.split(".")[1:-1]))


def expected_file(path: Path) -> Path:
    older = [p for p in path.parent.glob(f"{path.stem}.*.err") if version(p) <= sys.version_info[:2]]
    return max(older, key=version, default=path.with_suffix(".err"))


def diagnostics(source: str, module: bool) -> list[str]:
    try:
        driver.check_module(source) if module else driver.check(source)
    except CompileError as e:
        return [str(d.code) for d in e.diagnostics]
    return []


def macos_minimum(binary: Path, arch: str) -> str:
    loads = subprocess.run(["otool", "-arch", arch, "-l", str(binary)], capture_output=True, text=True, check=True)
    words = loads.stdout.split()
    if "LC_BUILD_VERSION" in words:
        return words[words.index("minos", words.index("LC_BUILD_VERSION")) + 1]
    return words[words.index("version", words.index("LC_VERSION_MIN_MACOSX")) + 1]


def gnu_gcc() -> bool:
    found = shutil.which("gcc")
    if found is None:
        return False
    version = subprocess.run([found, "--version"], check=False, capture_output=True, text=True).stdout
    return "Free Software Foundation" in version


GNU_GCC = gnu_gcc()
HAS_SQLMODEL = importlib.util.find_spec("sqlmodel") is not None
WRITTEN = [
    p
    for p in [*sorted((ROOT / "tests" / "run").glob("*/*.py")), ROOT / "examples" / "hello.py", *BENCHES]
    if HAS_SQLMODEL or not p.stem.startswith("sqlmodel_")
]
PROGRAM_ONLY = (
    "all_in_program",
    "argparse_",
    "arguments_change_receiver",
    "augmented_once",
    "local_objects_stay_apart",
    "random_reads_once",
    "recursive_reader_of_lender",
    "replace_once",
    "temporary_ends_before_store",
    "timeouts_out_of_range",
    "typed_dict_update_once",
    "async_graceful_shutdown",
    "async_wait_for_apart",
    "beyond_c_int",
    "borrow_written",
    "null_characters",
    "borrow_kept_when_call_raises",
    "branch_borrow_or_own",
    "nested_loops_change_items",
    "params_from_calls",
    "random_of_objects",
    "borrowed_into_constructor",
    "class_attributes_assigned",
    "constructor_reads_values",
    "decorators_arguments",
    "environ_name_with_equals",
    "requests_empty_proxy",
    "requests_environment_proxy_first",
    "requests_no_proxy_network",
    "function_value_runs_itself",
    "getpass_prompt",
    "kept_closure_entered_again",
    "guard_",
    "lending_",
    "index_checks_",
    "library_atexit",
    "library_contextvars",
    "library_functools_operator",
    "library_locale",
    "library_values_read_when_given",
    "locale_form_elsewhere",
    "library_warnings",
    "lookup_key_calls",
    "module_alias_asyncio",
    "module_values_end",
    "named_tuple_with_methods",
    "names_like_",
    "os_process_more",
    "program_without_main",
    "redirect_past_a_kept_stdout",
    "redirect_read_anywhere",
    "return_inferred",
    "returned_view",
    "serializer_beside_hash",
    "settings_by_name",
    "settings_dicts_joined",
    "settings_error_of_an_alias",
    "settings_given_and_broken",
    "settings_home_file",
    "settings_mixed_case",
    "settings_nested_key_case",
    "settings_null",
    "settings_second_alias",
    "shutil_system",
    "socket_timeouts",
    "sort_key_reads_other_fields",
    "sqlite_",
    "sqlmodel_",
    "standard_input_",
    "stdout_encoding",
    "stdout_reconfigured",
    "task_group_in_a_generator",
    "tempdir_asked_twice",
)
PROGRAMS = chosen.distinct("program", WRITTEN)
CALLABLE = chosen.distinct("module", (p for p in WRITTEN if not p.stem.startswith(PROGRAM_ONLY)))
OPTIMIZED = [p for p in WRITTEN if os.environ.get(chosen.SCOPE) == "all" or p in chosen.representatives()]


def long_function(steps: int) -> str:
    lines = ["def main() -> None:", "    words: list[str] = []"]
    for i in range(steps):
        lines += [f"    x{i} = len(words) + {i}", f"    if x{i} % 3 == 0:", f'        words.append("w" + str(x{i}))']
    lines.append("    print(len(words))")
    return "\n".join(lines) + GUARD


def starter(source: str) -> str:
    return "run_main" if "\nasync def main(" in source else "main"


def exported(path: Path) -> str:
    guard, source = '\nif __name__ == "__main__":', path.read_text()
    name = starter(source)
    runs = "" if name == "main" else f"\ndef {name}() -> None:\n    asyncio.run(main())\n\n"
    return source.replace(guard, f'{runs}\n__all__ = ["{name}"]\n{guard}')


def build_modules_beside(path: Path, others: list[Path], optimized: bool) -> None:
    def member(other: Path) -> grouped.Member:
        return grouped.Member(MODULE, extension_c(exported(other), "mod", None)[0], module_flags(optimized))

    grouped.build_together(path, others, member)


def run_as_module(
    path: Path, workdir: Path, origin: Origin | None = None, optimized: bool = False
) -> subprocess.CompletedProcess[str]:
    out = build_extension(exported(path), workdir, origin=origin)
    UNBUILT[out] = replace(UNBUILT[out], flags=module_flags(optimized))
    return run_importing(f"import mod\n\nmod.{starter(path.read_text())}()\n", workdir)


def put_before(folder: Path, text: str) -> list[str]:
    header_file = folder / "before.h"
    header_file.write_text(SYSTEM_NAMES + text)
    return ["-include", str(header_file)]


def run_binary(exe: Path, *args: str) -> subprocess.CompletedProcess[str]:
    done = subprocess.run([str(exe), *args], check=False, capture_output=True, text=True, timeout=TIMEOUT)
    return subprocess.CompletedProcess([exe.name, *args], done.returncode, done.stdout, done.stderr)


def clean_output(done: subprocess.CompletedProcess[str]) -> str:
    assert (done.returncode, done.stderr) == (0, "")
    return done.stdout


def settings() -> list[str | None]:
    return [os.environ.get(name) for name in RUN_SETTINGS]


def built_from(code: CProgram) -> tuple[str, tuple[str, ...]]:
    return reached(code.text), tuple(code.link)


def run_built(
    code: CProgram, flags: list[str], exe: Path, given: list[list[str]], source: str = ""
) -> list[subprocess.CompletedProcess[str]]:
    def run() -> list[subprocess.CompletedProcess[str]]:
        grouped.put(grouped.Member(exe.name, code, flags), exe)
        return [run_binary(exe, *args) for args in given]

    return cache.observed(
        "run",
        (cache.toolchain(), built_from(code), flags, exe.name, given, settings(), cache.surroundings(source)),
        run,
    )


def sanitized(name: str, code: CProgram) -> list[str]:
    busy = name in BUSY or any(called in code.text for called in SLOW_HASHES)
    return SANITIZED_BUSY if busy else SANITIZED


def run_c(code: CProgram, exe: Path) -> str:
    (done,) = run_built(code, SANITIZED, exe, [[]])
    return clean_output(done)


def named_files(source: str, origin: Origin | None) -> str:
    if origin is None:
        return ""
    found = [
        p for p in origin.root.rglob("*.py") if p.stem in source or p.stem == "__init__" or p.parent != origin.root
    ]
    return cache.digest(origin.name, origin.label, str(origin.prefix), cache.digest_files(found, origin.root))


def program_c(source: str, origin: Origin | None = None) -> CProgram:
    parts = (cache.compiler(), source, named_files(source, origin))
    return cache.computed("program", parts, lambda: driver.to_c(source, origin))


def program_name(name: str, sanitize: bool) -> str:
    return name if sanitize else f"{name}-release"


def build_beside(path: Path, others: list[Path], sanitize: bool = True, suffix: str = ".py") -> None:
    def member(other: Path) -> grouped.Member:
        code = program_c(other.with_suffix(suffix).read_text())
        flags = sanitized(other.stem, code) if sanitize else RELEASED
        return grouped.Member(program_name(other.stem, sanitize), code, flags)

    grouped.build_together(path, others, member)


def link_c(code: CProgram, flags: list[str], exe: Path) -> Path:
    parts = (cache.toolchain(), code, flags)
    cache.linked("exe", parts, exe, lambda: driver.compile_c(code, exe.with_suffix(".c"), flags, exe))
    return exe


def build_program(
    source: str, workdir: Path, name: str = "prog", sanitize: bool = True, origin: Origin | None = None
) -> Path:
    code = program_c(source, origin)
    return link_c(code, sanitized(name, code) if sanitize else RELEASED, workdir / program_name(name, sanitize))


def run_native(
    source: str, workdir: Path, name: str = "prog", sanitize: bool = True, origin: Origin | None = None
) -> subprocess.CompletedProcess[str]:
    code = program_c(source, origin)
    flags = sanitized(name, code) if sanitize else RELEASED
    (done,) = run_built(code, flags, workdir / program_name(name, sanitize), [[]], source)
    return done


TRACE = re.compile(
    r"Traceback \(most recent call last\):\n(?:  .*\n)*?  File \".+\", line (\d+), in .+\n([\w.]+)(?:: ((?s:.+)))?\n"
)


def blamed(stderr: str) -> str:
    found = TRACE.fullmatch(stderr.rpartition("another exception occurred:\n\n")[2])
    return f"panic at line {found[1]}: {found[3] or found[2]}\n" if found else stderr


def case_line(code: str, i: int) -> int:
    return code[: code.index(f"def case_{i}()")].count("\n") + 1


def run_cases(source: str, workdir: Path, given: list[list[str]]) -> list[subprocess.CompletedProcess[str]]:
    return run_built(program_c(source), SANITIZED, workdir / "cases", given, source)


def run_cpython(code: str) -> subprocess.CompletedProcess[str]:
    def run() -> subprocess.CompletedProcess[str]:
        return subprocess.run(
            [sys.executable, "-"], input=code, check=False, capture_output=True, text=True, timeout=TIMEOUT
        )

    return cache.observed("cpython", (cache.host(), code, settings(), cache.surroundings(code)), run)


def run_script(code: str, *args: str) -> subprocess.CompletedProcess[str]:
    command = [sys.executable, "-", *args]
    return subprocess.run(command, input=code, check=False, capture_output=True, text=True, timeout=TIMEOUT)


def same_as_cpython(program: str, args: list[str], folder: Path) -> None:
    done, want = run_binary(build_program(program, folder), *args), run_script(program, *args)
    assert (done.returncode, done.stdout, done.stderr) == (0, want.stdout, "")
    assert want.returncode == 0


def runs_as_cpython(code: str, workdir: Path, name: str = "prog") -> int:
    got, want = run_native(code, workdir, name), run_cpython(code)
    assert (got.returncode, got.stdout) == (PANIC[want.returncode], want.stdout)
    return want.returncode


def extension_c(source: str, name: str, origin: Origin | None) -> tuple[CProgram, str]:
    parts = (cache.compiler(), source, name, named_files(source, origin))
    return cache.computed("module", parts, lambda: driver.extension_code(source, name, origin))


def module_flags(optimized: bool = False) -> list[str]:
    return driver.extension_flags() if optimized else [*driver.extension_flags(), "-O0"]


def build_extension(source: str, workdir: Path, name: str = "mod", origin: Origin | None = None) -> Path:
    out = workdir / f"{name}{sysconfig.get_config_var('EXT_SUFFIX')}"
    code, stub = extension_c(source, name, origin)
    c_path, stub_path, _ = driver.extension_paths(out)
    c_path.write_text(code.text)
    stub_path.write_text(stub)
    UNBUILT[out], SOURCES[out] = grouped.Member(out.name, code, module_flags()), source
    return out


def build_waiting(folder: Path) -> dict[str, str]:
    members = {out: UNBUILT.pop(out) for out in list(UNBUILT) if out.is_relative_to(folder)}
    for out, member in members.items():
        grouped.put(member, out)
    return dict.fromkeys([grouped.PICK], next((m.picked for m in members.values() if m.name == MODULE), ""))


def run_importing(caller: str, path: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(path)}

    def run() -> subprocess.CompletedProcess[str]:
        given = {**env, **build_waiting(path)}
        return subprocess.run(
            [sys.executable, "-"], input=caller, env=given, check=False, capture_output=True, text=True, timeout=TIMEOUT
        )

    waiting = sorted((m.name, *built_from(m.code), m.flags) for out, m in UNBUILT.items() if out.is_relative_to(path))
    held = cache.digest(waiting, cache.digest_files((p for p in path.rglob("*") if p.suffix != ".c"), path))
    texts = [caller, *(p.read_text() for p in path.rglob("*.py")), *(SOURCES[out] for out in UNBUILT)]
    around = cache.surroundings("".join(texts))
    parts = (cache.host(), cache.toolchain(), caller, held, settings(), around)
    return cache.observed("module_run", parts, run)


def module_output(module: str, caller: str, workdir: Path) -> str:
    build_extension(module, workdir)
    return clean_output(run_importing(caller, workdir))


def write_files(root: Path, files: dict[str, str]) -> None:
    for name, text in files.items():
        (root / name).parent.mkdir(parents=True, exist_ok=True)
        (root / name).write_text(text)


def expected_output(path: Path) -> str:
    out = path.with_suffix(".out")
    if out.exists():
        return out.read_text()
    want = run_cpython(path.read_text())
    assert want.returncode == 0, want.stderr
    return want.stdout


def reported(calls: list[str]) -> str:
    lines = ["import mod", ""]
    for call in calls:
        lines += ["try:", f"    {call}", "except Exception as e:", "    print(type(e).__name__, e)"]
    return "\n".join(lines) + "\n"


def both(tmp_path: Path, module: str, caller: str) -> tuple[str, str]:
    compiled, source = tmp_path / "compiled", tmp_path / "source"
    compiled.mkdir()
    source.mkdir()
    (source / "mod.py").write_text(module)
    got, want = module_output(module, caller, compiled), run_importing(caller, source)
    assert want.returncode == 0, want.stderr
    return got, want.stdout


def generated_c(path: Path) -> str:
    return program_c(path.read_text()).text.replace(header("system/file.h"), "")


NO_SITES = (
    "static tt_site tt_site_at(int32_t at) { (void)at; return (tt_site){0}; }\n"
    'static const char *tt_trace_class(tt_error error) { (void)error; return "Exception"; }'
)


def harness_c(parts: list[Part]) -> CProgram:
    included = Included(lambda name: name)
    texts = included.texts(map(LIBRARIES.listed, parts))
    code = "\n".join([Literals().definition(), *runtime(), *definitions({"isspace"}), NO_SITES, *texts])
    return CProgram(code, included.link())

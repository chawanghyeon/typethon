import importlib.util
import os
import shutil
import subprocess
import sys
import sysconfig
from pathlib import Path

from typethon import driver
from typethon.codegen.emit_func import Literals
from typethon.codegen.emit_program import runtime
from typethon.codegen.headers import header
from typethon.codegen.unicode import definitions
from typethon.resolve.project import Origin

ROOT = Path(__file__).parents[2]
RUNNER = importlib.util.spec_from_file_location("bench_run", ROOT / "bench" / "run.py")
assert RUNNER is not None and RUNNER.loader is not None
BENCH = importlib.util.module_from_spec(RUNNER)
RUNNER.loader.exec_module(BENCH)
BENCHES = [ROOT / "bench" / f"{name}.py" for name, *_ in BENCH.BENCHES]
TIMEOUT = 60
PANIC = {0: 0, 1: 101}
GUARD = '\n\nif __name__ == "__main__":\n    main()\n'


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
PROGRAMS = [
    p
    for p in [*sorted((ROOT / "tests" / "run").glob("*/*.py")), ROOT / "examples" / "hello.py", *BENCHES]
    if HAS_SQLMODEL or not p.stem.startswith("sqlmodel_")
]
PROGRAM_ONLY = (
    "argparse_",
    "arguments_change_receiver",
    "augmented_once",
    "local_objects_stay_apart",
    "module_values_augmented",
    "random_reads_once",
    "recursive_reader_of_lender",
    "replace_once",
    "temporary_ends_before_store",
    "typed_dict_update_once",
    "branch_borrow_or_own",
    "module_table_filled_later",
    "nested_loops_change_items",
    "params_from_calls",
    "random_of_objects",
    "borrowed_into_constructor",
    "changed_globals",
    "class_attributes_assigned",
    "constructor_reads_values",
    "decorators_arguments",
    "function_value_runs_itself",
    "lending_",
    "global_rebound",
    "index_checks_alias",
    "library_functools_operator",
    "library_lru_cache",
    "lookup_key_calls",
    "program_without_main",
    "return_inferred",
    "returned_view",
    "sqlite_",
    "sqlmodel_",
)
CALLABLE = [p for p in PROGRAMS if "asyncio.run(" not in p.read_text() and not p.stem.startswith(PROGRAM_ONLY)]


def long_function(steps: int) -> str:
    lines = ["def main() -> None:", "    words: list[str] = []"]
    for i in range(steps):
        lines += [f"    x{i} = len(words) + {i}", f"    if x{i} % 3 == 0:", f'        words.append("w" + str(x{i}))']
    lines.append("    print(len(words))")
    return "\n".join(lines) + GUARD


def run_as_module(path: Path, workdir: Path, origin: Origin | None = None) -> subprocess.CompletedProcess[str]:
    guard = '\nif __name__ == "__main__":'
    build_extension(path.read_text().replace(guard, f'\n__all__ = ["main"]\n{guard}'), workdir, origin=origin)
    return run_importing("import mod\n\nmod.main()\n", workdir)


def run_binary(exe: Path) -> subprocess.CompletedProcess[str]:
    return subprocess.run([str(exe)], check=False, capture_output=True, text=True, timeout=TIMEOUT)


def clean_output(done: subprocess.CompletedProcess[str]) -> str:
    assert (done.returncode, done.stderr) == (0, "")
    return done.stdout


def run_c(code: str, exe: Path) -> str:
    flags = [*driver.C_FLAGS, *driver.SANITIZE_FLAGS, "-DTT_COUNT_ALLOCS"]
    driver.compile_c(code, exe.with_suffix(".c"), flags, exe)
    return clean_output(run_binary(exe))


def build_program(
    code: str, workdir: Path, name: str = "prog", sanitize: bool = True, origin: Origin | None = None
) -> Path:
    exe = workdir / (name if sanitize else f"{name}-release")
    driver.build(code, exe, sanitize=sanitize, count_allocs=sanitize, origin=origin)
    return exe


def run_native(
    code: str, workdir: Path, name: str = "prog", sanitize: bool = True, origin: Origin | None = None
) -> subprocess.CompletedProcess[str]:
    return run_binary(build_program(code, workdir, name, sanitize, origin))


def run_cpython(code: str) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        [sys.executable, "-"], input=code, check=False, capture_output=True, text=True, timeout=TIMEOUT
    )


def runs_as_cpython(code: str, workdir: Path) -> int:
    got, want = run_native(code, workdir), run_cpython(code)
    assert (got.returncode, got.stdout) == (PANIC[want.returncode], want.stdout)
    return want.returncode


def build_extension(code: str, workdir: Path, name: str = "mod", origin: Origin | None = None) -> Path:
    out = workdir / f"{name}{sysconfig.get_config_var('EXT_SUFFIX')}"
    driver.build_extension(code, out, origin=origin)
    return out


def run_importing(caller: str, path: Path) -> subprocess.CompletedProcess[str]:
    env = {**os.environ, "PYTHONPATH": str(path)}
    return subprocess.run(
        [sys.executable, "-"], input=caller, env=env, check=False, capture_output=True, text=True, timeout=TIMEOUT
    )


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
    return driver.to_c(path.read_text()).replace(header("system/file.h"), "")


def harness_c(parts: list[str], uses: set[str]) -> str:
    return "\n".join([Literals().definition(), *runtime(), *definitions({"isspace", *uses}), *parts])

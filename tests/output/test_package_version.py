from pathlib import Path

from support.native import both, module_output

READS = """from importlib.metadata import PackageNotFoundError, version

try:
    LINTER = version("ruff")
except PackageNotFoundError:
    LINTER = "none"

try:
    OTHER = version("a-package-no-one-has")
except PackageNotFoundError:
    OTHER = None


def of(name: str) -> str:
    return version(name)


def kept(name: str) -> str:
    try:
        return version(name)
    except PackageNotFoundError as error:
        return f"{error!r} {error} {error.name}"


def lacking() -> None:
    raise PackageNotFoundError("z")


def held() -> str:
    return f"{LINTER} {OTHER}"
"""

CALLS = """import importlib.metadata

import mod


def told(function, *given):
    try:
        print(function(*given))
    except Exception as e:
        missing = isinstance(e, importlib.metadata.PackageNotFoundError)
        print(type(e).__module__, repr(e), e, missing, getattr(e, "name", None))


told(mod.held)
told(mod.of, "pytest")
told(mod.of, "a-package-no-one-has")
told(mod.kept, "pytest")
told(mod.kept, "a-package-no-one-has")
told(mod.lacking)
told(mod.of, "")
"""

NOT_TEXT = """import importlib.metadata

import mod

importlib.metadata.version = lambda name: None
try:
    mod.of("ruff")
except TypeError as e:
    print(e)
"""


def test_a_module_reads_a_version_when_it_runs(tmp_path: Path) -> None:
    got, want = both(tmp_path, READS, CALLS)
    assert got == want


def test_a_package_without_a_version_is_a_type_error(tmp_path: Path) -> None:
    assert module_output(READS, NOT_TEXT, tmp_path) == "the metadata of the package has no version, but NoneType\n"

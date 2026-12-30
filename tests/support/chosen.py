import os
import re
import sys
from collections.abc import Iterable
from pathlib import Path

ROOT = Path(__file__).parents[2]
TESTS = ROOT / "tests"
LISTED = TESTS / "support" / "representatives.txt"
COVERED = TESTS / "support" / "covered.txt"
SCOPE = "TYPETHON_TEST_SCOPE"
RELATED = 24
ALWAYS = (
    "tests/repo/test_core_names.py",
    "tests/repo/test_declared_headers.py",
    "tests/repo/test_duplicates.py",
    "tests/repo/test_fixes.py",
    "tests/repo/test_hooks.py",
    "tests/repo/test_layout.py",
    "tests/repo/test_unused.py",
    "tests/repo/test_unused_runtime.py",
)
BY_CASE = (
    "tests/suites/test_ui.py",
    "tests/suites/test_run.py",
    "tests/suites/test_modules.py",
    "tests/suites/test_project.py",
    "tests/suites/test_bench.py",
    "tests/server/test_web.py",
)
WATCHES = {
    r"docs/|skills/": "tests/compiler/test_docs.py",
    r"src/typethon/(diagnostics|validate)/|tests/ui/": "tests/compiler/test_codes.py",
    r"src/typethon/(typeck|resolve|expand|validate)/": "tests/compiler/test_check.py",
    r"src/typethon/mir/": "tests/compiler/test_borrowck.py tests/compiler/test_ranges.py tests/compiler/test_drops.py",
    r"src/typethon/(cli|driver|items|cuts|serve)\.py": "tests/output/test_cli.py",
    r"src/typethon/(backend|importer|manifest)\.py": "tests/output/test_backend.py tests/output/test_importer.py",
    r"src/typethon/codegen/(extension|python_\w+|exports|raised_classes|special_slots|module_uses)\.py": (
        "tests/output/test_extension.py tests/output/test_extension_values.py"
    ),
    r"src/typethon/codegen/stub\.py": "tests/output/test_stub.py",
    r"src/typethon/((units|objects)\.py|codegen/|runtime/)": "tests/compiler/test_units.py",
    r"src/typethon/(libraries/re/|runtime/text/re)": (
        "tests/compiler/test_regex.py tests/compiler/test_regex_run_time.py"
    ),
    r"src/typethon/(libraries/http/|runtime/client/)": "tests/server/test_client.py",
    r"src/typethon/runtime/json/": "tests/server/test_json_runtime.py",
    r"src/typethon/runtime/(server|aio)/": "tests/server/test_http.py tests/server/test_stream.py",
}
IMPORTS = {
    "auth": ("hashlib", "hmac", "secrets", "base64", "jwt", "jose", "passlib", "pwdlib", "bcrypt"),
    "filesystem": ("pathlib", "os", "shutil", "tempfile", "subprocess"),
    "http": ("httpx", "httpx2", "requests", "urllib.request"),
}


def representatives() -> list[Path]:
    return [ROOT / line for line in LISTED.read_text().split()]


def covered(kind: str) -> set[Path]:
    lines = COVERED.read_text().splitlines()
    return {ROOT / name for held, name in (line.split(" ", 1) for line in lines) if held == kind}


def distinct(kind: str, cases: Iterable[Path]) -> list[Path]:
    left_out = covered(kind) if os.environ.get(SCOPE) == "distinct" else set[Path]()
    return [path for path in cases if path not in left_out]


def case_of(name: str) -> Path:
    path = ROOT / name
    whole = [p / "main.py" for p in path.parents if p.parent.name == "projects"]
    served = [p / "app" / "main.py" for p in path.parents if p.parent == TESTS / "web"]
    folder = ROOT / "bench" if name.startswith("bench/") else path.parent
    beside = folder / f"{path.name.partition('.')[0]}.py"
    return next((p for p in [*whole, *served] if p.exists()), beside)


def users_of(folder: str) -> list[Path]:
    names = "|".join(map(re.escape, IMPORTS.get(folder, (folder, folder.replace("_", ".")))))
    imported = re.compile(rf"^(?:import|from) (?:{names})\b", re.MULTILINE)
    found = [p for kind in ("run", "web") for p in (TESTS / kind).glob("*/*.py") if imported.search(p.read_text())]
    return sorted(found, key=lambda p: p.stat().st_size)[:RELATED]


def cases(changed: Iterable[str]) -> frozenset[Path]:
    given = list(changed)
    found = {case_of(name) for name in given if re.match(r"tests/(run|ui|web)/|bench/(rust/src/bin/)?\w+\.", name)}
    for folder in {m[1] for name in given if (m := re.match(r"src/typethon/libraries/(\w+)/", name))}:
        found.update(users_of(folder))
    if any(name.startswith(("src/typethon/", "tests/support/representatives")) for name in given):
        found.update(representatives())
    return frozenset(found)


def modules(changed: Iterable[str]) -> list[str]:
    given = list(changed)
    edited = [name for name in given if re.fullmatch(r"tests/\w+/test_\w+\.py", name) and (ROOT / name).exists()]
    watching = [listed for pattern, listed in WATCHES.items() if any(re.match(pattern, name) for name in given)]
    return list(dict.fromkeys([*ALWAYS, *BY_CASE, *edited, *" ".join(watching).split()]))


def wanted(module: str, function: str, case: Path | None, changed: Iterable[str], chosen: frozenset[Path]) -> bool:
    if module not in BY_CASE:
        return True
    if case is None:
        return module in changed
    compiler = any(name.startswith("src/typethon/") for name in changed)
    return case in chosen or (compiler and function == "test_rejected_with_expected_error")


if __name__ == "__main__":
    print(*modules(sys.argv[1:]))

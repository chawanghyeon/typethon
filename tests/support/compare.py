import argparse
import json
import os
import shutil
import subprocess
import sys
import time
from collections.abc import Iterable
from concurrent.futures import ProcessPoolExecutor
from pathlib import Path

ROOT = Path(__file__).parents[2]
FOLDERS = ("tests/run", "tests/ui", "tests/web", "bench")
KEPT = Path.home() / ".cache" / "typethon" / "compared"
SHOWN = 5


def programs() -> list[str]:
    found = [p.relative_to(ROOT) for folder in FOLDERS for p in (ROOT / folder).rglob("*.py")]
    return sorted(str(p) for p in found if "projects" not in p.parts)


def emitted(name: str) -> tuple[str, list[str], float]:
    from typethon import driver
    from typethon.diagnostics.errors import CompileError
    from typethon.resolve.project import script

    begun, path = time.process_time(), ROOT / name
    try:
        made = driver.to_c(path.read_text(), script(path))
        text = made if isinstance(made, str) else made.text
    except CompileError as e:
        text = str(e)
    return name, sorted(set(text.splitlines())), time.process_time() - begun


def emit(names: list[str], workers: int) -> None:
    with ProcessPoolExecutor(workers) as pool:
        for found in pool.map(emitted, names, chunksize=4):
            print(json.dumps(found))


def rows(source: Path, names: Iterable[str], workers: int) -> dict[str, tuple[set[str], float]]:
    done = subprocess.run(
        [sys.executable, __file__, "--emit", "-j", str(workers), *names],
        env={**os.environ, "PYTHONPATH": str(source)},
        capture_output=True,
        text=True,
        check=True,
    )
    found = (json.loads(line) for line in done.stdout.splitlines())
    return {name: (set(lines), spent) for name, lines, spent in found}


def exported(commit: str) -> Path:
    sha = subprocess.run(["git", "rev-parse", commit], cwd=ROOT, capture_output=True, text=True, check=True).stdout
    tree = KEPT / sha.strip()
    if not (tree / "src").exists():
        shutil.rmtree(KEPT, ignore_errors=True)
        subprocess.run([ROOT / "scripts" / "export-index", tree, commit], cwd=ROOT, check=True)
    return tree / "src"


def compare(commit: str, names: list[str], workers: int) -> int:
    old, new = (rows(source, names, workers) for source in (exported(commit), ROOT / "src"))
    differing = [name for name in names if old[name][0] != new[name][0]]
    for name in differing:
        before, after = old[name][0], new[name][0]
        print(name)
        for mark, lines in (("-", before - after), ("+", after - before)):
            print("".join(f"  {mark} {line[:200]}\n" for line in sorted(lines)[:SHOWN]), end="")
    spent = [sum(seconds for _, seconds in found.values()) for found in (old, new)]
    print(f"{len(names)} programs, {len(differing)} differ, CPU {spent[0]:.1f} s before and {spent[1]:.1f} s after")
    return len(differing) > 0


def main() -> int:
    parser = argparse.ArgumentParser(description="compare the C of every test program with the C a commit gives")
    parser.add_argument("names", nargs="*", help="a commit, then the programs; every program when none is named")
    parser.add_argument("-j", type=int, default=4)
    parser.add_argument("--emit", action="store_true")
    args = parser.parse_args()
    if args.emit:
        emit(args.names, args.j)
        return 0
    commit, *names = args.names or ["origin/main"]
    return compare(commit, names or programs(), args.j)


if __name__ == "__main__":
    sys.exit(main())

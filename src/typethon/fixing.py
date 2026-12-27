from pathlib import Path

from typethon.diagnostics.errors import (
    CompileError,
    Diagnostic,
    SourceFile,
    apply_fixes_to,
    file_slot,
    fixable,
)
from typethon.resolve.project import script
from typethon.shipped import is_installed
from typethon.targets import Target

FIX_ROUNDS = 50
PROJECT_MARKS = ("pyproject.toml", ".git")


def project_of(path: Path) -> Path | None:
    marked = (folder for folder in path.resolve().parents if any((folder / name).exists() for name in PROJECT_MARKS))
    return next(marked, None)


def same_project(target: Target, path: Path) -> bool:
    if is_installed(path.resolve()) and not is_installed(target.path.resolve()):
        return False
    home = project_of(target.path)
    within = home is not None or path.resolve().is_relative_to(script(target.path).root)
    return project_of(path) == home and within


def outside_files(target: Target, error: CompileError) -> dict[int, str]:
    paths = [f.path for f in error.files[:-1]]
    return {slot: path for slot, path in enumerate(paths) if not same_project(target, Path(path))}


def reached_files(d: Diagnostic, error: CompileError) -> set[int]:
    edits = d.fix.edits if d.fix is not None else ()
    return {file_slot(e.span) % max(len(error.files), 1) for e in edits}


def left_alone(target: Target, error: CompileError, unsafe: bool) -> str:
    outside = outside_files(target, error)
    wanted = [d for d in error.diagnostics if fixable(d, unsafe)]
    slots = sorted({slot for d in wanted for slot in reached_files(d, error) if slot in outside})
    if not slots:
        return ""
    verb, them = ("belongs", "it") if len(slots) == 1 else ("belong", "them")
    names = ", ".join(outside[slot] for slot in slots)
    return f"not fixed: {names} {verb} to another project; run `typethon check --fix` on {them} there\n"


def fixed_files(target: Target, error: CompileError, source: str, unsafe: bool) -> tuple[list[SourceFile], int]:
    files = error.files or [SourceFile(target.shown, source)]
    outside = outside_files(target, error)
    ours = [d for d in error.diagnostics if reached_files(d, error).isdisjoint(outside)]
    texts, count = apply_fixes_to([f.text for f in files], ours, unsafe)
    paths = [*(f.path for f in files[:-1]), target.shown]
    changed = [SourceFile(path, text) for path, f, text in zip(paths, files, texts, strict=True) if text != f.text]
    return changed, count


def fix_target(target: Target, unsafe: bool) -> tuple[int, dict[str, None]]:
    total, names, source = 0, dict[str, None](), ""
    for number in range(FIX_ROUNDS):
        try:
            source = source if number else target.source()
            target.check(source)
            break
        except CompileError as e:
            changed, count = fixed_files(target, e, source, unsafe)
        for file in changed:
            with Path(file.path).open("w", encoding="utf-8", newline="") as f:
                f.write(file.text)
        source = next((f.text for f in changed if f.path == target.shown), source)
        names |= dict.fromkeys(f.path for f in changed)
        total += count
        if not count:
            break
    return total, names


def fix_targets(targets: list[Target], unsafe: bool) -> str:
    done = [fix_target(target, unsafe) for target in targets]
    total, names = sum(count for count, _ in done), dict.fromkeys(name for _, changed in done for name in changed)
    return f"fixed {total} error{'s' * (total != 1)} in {', '.join(names)}\n" if total else ""

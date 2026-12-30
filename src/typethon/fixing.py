from pathlib import Path

from typethon.diagnostics.codes import Code
from typethon.diagnostics.errors import (
    Applicability,
    CompileError,
    Diagnostic,
    SourceFile,
    Types,
    apply_fixes_to,
    file_slot,
    fixable,
)
from typethon.resolve.project import script
from typethon.shipped import is_installed
from typethon.targets import Target

FIX_ROUNDS = 50
LATE = (Types.WIDENED, Types.GUESSED)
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


def finds_type(d: Diagnostic) -> bool:
    guessed = d.code == Code.MISSING_ANNOTATION and d.fix is not None and d.fix.applicability == Applicability.UNSAFE
    return guessed or (d.fix is not None and d.fix.types in (Types.FOUND, *LATE))


def known_first(found: list[Diagnostic], unsafe: bool) -> list[Diagnostic]:
    late = {kind: [d for d in found if d.fix is not None and d.fix.types is kind] for kind in LATE}
    for kind in LATE:
        sooner = [d for d in found if d not in late[kind]]
        if not any(fixable(d, unsafe) for d in sooner):
            return found
        found = sooner
    return found


class Rounds:
    def __init__(self, unsafe: bool) -> None:
        self.unsafe, self.typed, self.kept = unsafe, False, 0

    def applied(self, found: list[Diagnostic]) -> list[Diagnostic]:
        self.typed = self.typed or any(finds_type(d) for d in found if fixable(d, self.unsafe))
        trusting = [d for d in found if d.fix is not None and d.fix.types is Types.TRUSTED and fixable(d, self.unsafe)]
        self.kept = len(trusting) if self.typed else 0
        return known_first([d for d in found if d not in trusting] if self.typed else found, self.unsafe)


def ours(target: Target, error: CompileError) -> list[Diagnostic]:
    outside = outside_files(target, error)
    return [d for d in error.diagnostics if reached_files(d, error).isdisjoint(outside)]


def fixed_files(target: Target, error: CompileError, source: str, unsafe: bool) -> tuple[list[SourceFile], int]:
    files = error.files or [SourceFile(target.shown, source)]
    texts, count = apply_fixes_to([f.text for f in files], [*error.diagnostics], unsafe)
    paths = [*(f.path for f in files[:-1]), target.shown]
    changed = [SourceFile(path, text) for path, f, text in zip(paths, files, texts, strict=True) if text != f.text]
    return changed, count


def fix_target(target: Target, unsafe: bool) -> tuple[int, dict[str, None], int]:
    total, names, source, rounds = 0, dict[str, None](), "", Rounds(unsafe)
    for number in range(FIX_ROUNDS):
        try:
            source = source if number else target.source()
            target.check(source)
            rounds.kept = 0
            break
        except CompileError as e:
            error = CompileError(*rounds.applied(ours(target, e)), files=e.files)
            changed, count = fixed_files(target, error, source, unsafe)
        for file in changed:
            with Path(file.path).open("w", encoding="utf-8", newline="") as f:
                f.write(file.text)
        source = next((f.text for f in changed if f.path == target.shown), source)
        names |= dict.fromkeys(f.path for f in changed)
        total += count
        if not count:
            break
    return total, names, rounds.kept


def fix_targets(targets: list[Target], unsafe: bool) -> str:
    done = [fix_target(target, unsafe) for target in targets]
    total, names = sum(count for count, _, _ in done), dict.fromkeys(name for _, changed, _ in done for name in changed)
    kept = sum(left for _, _, left in done)
    tests = "test that has" if kept == 1 else "tests that have"
    left = f"kept {kept} {tests} one answer by a type written now: check that type first\n" if kept else ""
    return (f"fixed {total} error{'s' * (total != 1)} in {', '.join(names)}\n" if total else "") + left

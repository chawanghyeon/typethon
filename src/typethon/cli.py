import argparse
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path

from typethon import driver, serve
from typethon.diagnostics.codes import Code, explanation, summary
from typethon.diagnostics.errors import (
    CompileError,
    Diagnostic,
    InternalError,
    SourceFile,
    UsageError,
    apply_fixes_to,
    file_slot,
    fixable,
    render_json,
    render_text,
)
from typethon.resolve.project import script

FIX_ROUNDS = 50
PROJECT_MARKS = ("pyproject.toml", ".git")


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="typethon")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("file", type=Path)
    common.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="text prints each error with its source line to stderr; json prints the list of errors to stdout",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", parents=[common], help="check types and ownership without building")
    check.add_argument("--module", action="store_true", help="check an extension module Python imports")
    check.add_argument("--fix", action="store_true", help="apply each safe fix to the file, then report what is left")
    check.add_argument("--unsafe-fixes", action="store_true", help="with --fix, apply unsafe fixes too")
    sub.add_parser("mir", parents=[common], help="print each function's MIR before the borrow check")
    build = sub.add_parser("build", parents=[common], help="compile to a native executable through C")
    build.add_argument("-o", "--out", type=Path, help="output path (default: next to the source file)")
    build.add_argument("--module", action="store_true", help="build an extension module Python can import")
    build.add_argument("--sanitize", action="store_true", help="build with AddressSanitizer and UBSan")
    sub.add_parser("explain", help="explain an error code, or list them all").add_argument("code", nargs="?")
    run = sub.add_parser("run", parents=[common], help="build into a temporary folder and run")
    run.add_argument("--sanitize", action="store_true", help="build with AddressSanitizer and UBSan")
    server = sub.add_parser("serve", parents=[common], help="build a program with a FastAPI `app` and run it")
    server.add_argument("--host", default="127.0.0.1", help="bind socket to this host")
    server.add_argument("--port", type=int, default=8000, help="bind socket to this port")
    server.add_argument("--reload", action="store_true", help="rebuild and restart when a .py file here changes")
    server.add_argument("--no-access-log", action="store_true", help="do not log each request")
    server.add_argument("--timeout-graceful-shutdown", type=int, metavar="SECONDS", help="longest wait for shutdown")
    args = parser.parse_args(argv)
    if args.command == "explain":
        return explain(args.code)
    if getattr(args, "module", False) and getattr(args, "sanitize", False):
        parser.error("--sanitize needs an interpreter built with AddressSanitizer; build the module without it")
    try:
        source = args.file.read_text()
    except OSError as e:
        print(f"typethon: can't open file '{args.file}': [Errno {e.errno}] {e.strerror}", file=sys.stderr)
        return 2
    try:
        source = fix_file(args) if getattr(args, "fix", False) else source
        return command(args, source)
    except CompileError as e:
        report(args, source, e)
        print(left_alone(args, e) if getattr(args, "fix", False) else "", end="", file=sys.stderr)
        return 1
    except UsageError as e:
        print(f"typethon: {e}", file=sys.stderr)
        return 1
    except InternalError as e:
        print(f"typethon: internal compiler error: {e}", file=sys.stderr)
        return 101


def explain(name: str | None) -> int:
    if name is None:
        width = max(map(len, Code)) + 2
        print("".join(f"{code:<{width}}{summary(code)}\n" for code in Code), end="")
        return 0
    if name not in set(map(str, Code)):
        print(f"typethon: unknown error code `{name}`; `typethon explain` lists them", file=sys.stderr)
        return 1
    print(explanation(Code(name)), end="")
    return 0


def report(args: argparse.Namespace, source: str, error: CompileError) -> None:
    if args.format == "json":
        print(render_json(error.diagnostics, source, str(args.file), error.files), end="")
    else:
        print(render_text(error.diagnostics, source, str(args.file), error.files), end="", file=sys.stderr)


def checked(args: argparse.Namespace, source: str) -> None:
    origin = script(args.file)
    driver.check_module(source, origin) if args.module else driver.check(source, origin)


def project_of(path: Path) -> Path | None:
    marked = (folder for folder in path.resolve().parents if any((folder / name).exists() for name in PROJECT_MARKS))
    return next(marked, None)


def same_project(args: argparse.Namespace, path: Path) -> bool:
    home = project_of(args.file)
    within = home is not None or path.resolve().is_relative_to(script(args.file).root)
    return project_of(path) == home and within


def outside_files(args: argparse.Namespace, error: CompileError) -> dict[int, str]:
    paths = [f.path for f in error.files[:-1]]
    return {slot: path for slot, path in enumerate(paths) if not same_project(args, Path(path))}


def reached_files(d: Diagnostic, error: CompileError) -> set[int]:
    edits = d.fix.edits if d.fix is not None else ()
    return {file_slot(e.span) % max(len(error.files), 1) for e in edits}


def left_alone(args: argparse.Namespace, error: CompileError) -> str:
    outside = outside_files(args, error)
    wanted = [d for d in error.diagnostics if fixable(d, args.unsafe_fixes)]
    slots = sorted({slot for d in wanted for slot in reached_files(d, error) if slot in outside})
    if not slots:
        return ""
    verb, them = ("belongs", "it") if len(slots) == 1 else ("belong", "them")
    names = ", ".join(outside[slot] for slot in slots)
    return f"not fixed: {names} {verb} to another project; run `typethon check --fix` on {them} there\n"


def fixed_files(args: argparse.Namespace, error: CompileError, source: str) -> tuple[list[SourceFile], int]:
    files = error.files or [SourceFile(str(args.file), source)]
    outside = outside_files(args, error)
    ours = [d for d in error.diagnostics if reached_files(d, error).isdisjoint(outside)]
    texts, count = apply_fixes_to([f.text for f in files], ours, args.unsafe_fixes)
    paths = [*(f.path for f in files[:-1]), str(args.file)]
    changed = [SourceFile(path, text) for path, f, text in zip(paths, files, texts, strict=True) if text != f.text]
    return changed, count


def fix_file(args: argparse.Namespace) -> str:
    total, names = 0, dict[str, None]()
    with args.file.open(encoding="utf-8", newline="") as f:
        source = f.read()
    for _ in range(FIX_ROUNDS):
        try:
            checked(args, source)
            break
        except CompileError as e:
            changed, count = fixed_files(args, e, source)
        for file in changed:
            with Path(file.path).open("w", encoding="utf-8", newline="") as f:
                f.write(file.text)
        source = next((f.text for f in changed if f.path == str(args.file)), source)
        names |= dict.fromkeys(f.path for f in changed)
        total += count
        if not count:
            break
    if total:
        print(f"fixed {total} error{'s' * (total != 1)} in {', '.join(names)}", file=sys.stderr)
    return source


def build_program(args: argparse.Namespace, source: str, out: Path) -> None:
    driver.build(source, out, args.sanitize, origin=script(args.file))


def command(args: argparse.Namespace, source: str) -> int:
    if args.command == "check":
        checked(args, source)
        if args.format == "json":
            print(render_json([], source, str(args.file)), end="")
    elif args.command == "mir":
        print(driver.mir(source, script(args.file)), end="")
    elif args.command == "build":
        return build_file(args, source)
    elif args.command == "serve":
        return serve_file(args, source)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / args.file.stem
            build_program(args, source, exe)
            return subprocess.run([str(exe)], check=False).returncode
    return 0


def rebuilt(args: argparse.Namespace, out: Path) -> bool:
    source = args.file.read_text()
    try:
        driver.build(source, out, origin=script(args.file))
    except CompileError as e:
        report(args, source, e)
        return False
    return True


def serve_file(args: argparse.Namespace, source: str) -> int:
    origin = script(args.file)
    if not driver.serves(source, origin):
        raise UsageError(f"'{args.file}' has no module-level `app = FastAPI(...)` for `typethon serve` to run")
    options = ["--host", args.host, "--port", str(args.port), *(["--no-access-log"] if args.no_access_log else [])]
    if args.timeout_graceful_shutdown is not None:
        options.append(f"--timeout-graceful-shutdown={args.timeout_graceful_shutdown}")
    watch = origin.root if args.reload else None
    return serve.supervise(lambda out: rebuilt(args, out), watch, options)


def build_file(args: argparse.Namespace, source: str) -> int:
    extension = args.file.with_name(args.file.stem + sysconfig.get_config_var("EXT_SUFFIX"))
    out = args.out or (extension if args.module else args.file.with_suffix(""))
    written = driver.extension_paths(out) if args.module else driver.executable_paths(out)
    if args.file.resolve() in [p.resolve() for p in written]:
        print(f"typethon: building would overwrite the source file '{args.file}'; pass -o", file=sys.stderr)
        return 1
    if args.module:
        driver.build_extension(source, out, origin=script(args.file))
    else:
        build_program(args, source, out)
    return 0


if __name__ == "__main__":
    sys.exit(main())

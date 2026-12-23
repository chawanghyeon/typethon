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
    InternalError,
    SourceFile,
    UsageError,
    apply_fixes_to,
    render_json,
    render_text,
)
from typethon.resolve.project import script

FIX_ROUNDS = 50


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


def fixed_files(error: CompileError, source: str, unsafe: bool) -> tuple[str, int]:
    files = error.files or [SourceFile("", source)]
    texts, count = apply_fixes_to([f.text for f in files], error.diagnostics, unsafe)
    for file, text in zip(files[:-1], texts[:-1], strict=True):
        if text != file.text:
            with Path(file.path).open("w", encoding="utf-8", newline="") as f:
                f.write(text)
    return texts[-1], count


def fixes_applied(args: argparse.Namespace, source: str) -> tuple[str, int]:
    total = 0
    for _ in range(FIX_ROUNDS):
        try:
            checked(args, source)
        except CompileError as e:
            source, count = fixed_files(e, source, args.unsafe_fixes)
            total += count
            if count:
                continue
        break
    return source, total


def fix_file(args: argparse.Namespace) -> str:
    with args.file.open(encoding="utf-8", newline="") as f:
        source, total = fixes_applied(args, f.read())
    if total:
        with args.file.open("w", encoding="utf-8", newline="") as f:
            f.write(source)
        print(f"fixed {total} error{'s' * (total != 1)}", file=sys.stderr)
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

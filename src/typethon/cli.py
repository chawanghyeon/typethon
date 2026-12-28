import argparse
import subprocess
import sys
import sysconfig
import tempfile
from importlib.metadata import version
from pathlib import Path

from typethon import driver, serve
from typethon.diagnostics.codes import Code, explanation, summary
from typethon.diagnostics.errors import CompileError, InternalError, UsageError
from typethon.diagnostics.printed import distinct, json_of, render_json, render_text, sources_of, text_of
from typethon.fixing import fix_targets, left_alone
from typethon.resolve.project import script
from typethon.targets import file_target, folder_targets, text_in


def command_line() -> argparse.ArgumentParser:
    parser = argparse.ArgumentParser(prog="typethon")
    parser.add_argument("--version", action="version", version=f"typethon {version('typethon')}")
    common = argparse.ArgumentParser(add_help=False)
    common.add_argument("file", type=Path)
    common.add_argument(
        "--format",
        choices=["text", "json"],
        default="text",
        help="text prints each error with its source line to stderr; json prints the list of errors to stdout",
    )
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", parents=[common], help="check types and ownership of a file or a folder")
    check.add_argument("--module", action="store_true", help="check an extension module Python imports")
    check.add_argument("--fix", action="store_true", help="apply each safe fix, then report what is left")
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
    return parser


def main(argv: list[str] | None = None) -> int:
    parser = command_line()
    args = parser.parse_args(argv)
    if args.command == "explain":
        return explain(args.code)
    if getattr(args, "module", False) and getattr(args, "sanitize", False):
        parser.error("--sanitize needs an interpreter built with AddressSanitizer; build the module without it")
    try:
        if not (args.command == "check" and args.file.is_dir()):
            args.file.open("rb").close()
    except OSError as e:
        print(f"typethon: can't open file '{args.file}': [Errno {e.errno}] {e.strerror}", file=sys.stderr)
        return 2
    return finished(args)


def finished(args: argparse.Namespace) -> int:
    source = ""
    try:
        if args.command == "check":
            return check_files(args)
        source = text_in(args.file)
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


def check_files(args: argparse.Namespace) -> int:
    folder = args.file.is_dir()
    targets = folder_targets(args.file, args.module) if folder else [file_target(args.file, args.module)]
    print(fix_targets(targets, args.unsafe_fixes) if args.fix else "", end="", file=sys.stderr)
    found, left = [], dict[str, None]()
    for target in targets:
        source = ""
        try:
            source = target.source()
            target.check(source)
        except CompileError as e:
            found += [(d, sources_of(source, target.shown, e.files)) for d in e.diagnostics]
            left[left_alone(target, e, args.unsafe_fixes) if args.fix else ""] = None
    found = distinct(found)
    if args.format == "json":
        print(json_of(found), end="")
    elif found:
        print(text_of(found), end="", file=sys.stderr)
    print("".join(left), end="", file=sys.stderr)
    return 1 if found else 0


def build_program(args: argparse.Namespace, source: str, out: Path) -> None:
    driver.build(source, out, args.sanitize, origin=script(args.file))


def command(args: argparse.Namespace, source: str) -> int:
    if args.command == "mir":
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
    if driver.commands(source, origin):
        built = f"build it with `typethon build {args.file}` and start the result with its own arguments"
        raise UsageError(f"the guard of '{args.file}' does more than start the server: {built}")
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

import argparse
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path

from typethon import driver
from typethon.errors import CompileError, InternalError, UsageError, render_json, render_text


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
    sub.add_parser("mir", parents=[common], help="print each function's MIR before the borrow check")
    build = sub.add_parser("build", parents=[common], help="compile to a native executable through C")
    build.add_argument("-o", "--out", type=Path, help="output path (default: next to the source file)")
    build.add_argument("--module", action="store_true", help="build an extension module Python can import")
    build.add_argument("--sanitize", action="store_true", help="build with AddressSanitizer and UBSan")
    run = sub.add_parser("run", parents=[common], help="build into a temporary folder and run")
    run.add_argument("--sanitize", action="store_true", help="build with AddressSanitizer and UBSan")
    args = parser.parse_args(argv)
    if getattr(args, "module", False) and getattr(args, "sanitize", False):
        parser.error("--sanitize needs an interpreter built with AddressSanitizer; build the module without it")
    try:
        source = args.file.read_text()
    except OSError as e:
        print(f"typethon: can't open file '{args.file}': [Errno {e.errno}] {e.strerror}", file=sys.stderr)
        return 2
    try:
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


def report(args: argparse.Namespace, source: str, error: CompileError) -> None:
    if args.format == "json":
        print(render_json(error.diagnostics, source, str(args.file)), end="")
    else:
        print(render_text(error.diagnostics, source, str(args.file)), end="", file=sys.stderr)


def command(args: argparse.Namespace, source: str) -> int:
    if args.command == "check":
        driver.check_module(source) if args.module else driver.check(source)
        if args.format == "json":
            print(render_json([], source, str(args.file)), end="")
    elif args.command == "mir":
        print(driver.mir(source), end="")
    elif args.command == "build":
        return build_file(args, source)
    else:
        with tempfile.TemporaryDirectory() as tmp:
            exe = Path(tmp) / args.file.stem
            driver.build(source, exe, args.sanitize)
            return subprocess.run([str(exe)], check=False).returncode
    return 0


def build_file(args: argparse.Namespace, source: str) -> int:
    extension = args.file.with_name(args.file.stem + sysconfig.get_config_var("EXT_SUFFIX"))
    out = args.out or (extension if args.module else args.file.with_suffix(""))
    written = driver.extension_paths(out) if args.module else driver.executable_paths(out)
    if args.file.resolve() in [p.resolve() for p in written]:
        print(f"typethon: building would overwrite the source file '{args.file}'; pass -o", file=sys.stderr)
        return 1
    if args.module:
        driver.build_extension(source, out)
    else:
        driver.build(source, out, args.sanitize)
    return 0


if __name__ == "__main__":
    sys.exit(main())

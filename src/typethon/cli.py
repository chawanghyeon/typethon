import argparse
import subprocess
import sys
import sysconfig
import tempfile
from pathlib import Path

from typethon import driver
from typethon.errors import CompileError, InternalError, UsageError


def main(argv: list[str] | None = None) -> int:
    parser = argparse.ArgumentParser(prog="typethon")
    sub = parser.add_subparsers(dest="command", required=True)
    check = sub.add_parser("check", help="check types and ownership without building")
    check.add_argument("file", type=Path)
    mir = sub.add_parser("mir", help="print each function's MIR before the borrow check")
    mir.add_argument("file", type=Path)
    build = sub.add_parser("build", help="compile to a native executable through C")
    build.add_argument("file", type=Path)
    build.add_argument("-o", "--out", type=Path, help="output path (default: next to the source file)")
    build.add_argument("--module", action="store_true", help="build an extension module Python can import")
    build.add_argument("--sanitize", action="store_true", help="build with AddressSanitizer and UBSan")
    run = sub.add_parser("run", help="build into a temporary folder and run")
    run.add_argument("file", type=Path)
    run.add_argument("--sanitize", action="store_true", help="build with AddressSanitizer and UBSan")
    args = parser.parse_args(argv)
    if getattr(args, "module", False) and args.sanitize:
        parser.error("--sanitize needs an interpreter built with AddressSanitizer; build the module without it")
    try:
        source = args.file.read_text()
    except OSError as e:
        print(f"typethon: can't open file '{args.file}': [Errno {e.errno}] {e.strerror}", file=sys.stderr)
        return 2
    try:
        return command(args, source)
    except CompileError as e:
        print(f"{args.file}:{e}", file=sys.stderr)
        return 1
    except UsageError as e:
        print(f"typethon: {e}", file=sys.stderr)
        return 1
    except InternalError as e:
        print(f"typethon: internal compiler error: {e}", file=sys.stderr)
        return 101


def command(args: argparse.Namespace, source: str) -> int:
    if args.command == "check":
        driver.check(source)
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

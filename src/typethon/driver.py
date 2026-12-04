import ast
import subprocess
from pathlib import Path

from typethon.borrowck import check_borrows
from typethon.build import build as build_mir
from typethon.check import check_types
from typethon.emit_c import generate
from typethon.errors import CompileError
from typethon.mir import Body, show_body
from typethon.program import Program

C_FLAGS = ["-std=c11", "-O3", "-fwrapv", "-ffp-contract=off", "-fno-math-errno", "-w"]
SANITIZE_FLAGS = ["-fsanitize=address,undefined", "-fno-omit-frame-pointer", "-g"]


def parse(source: str) -> ast.Module:
    try:
        return ast.parse(source)
    except SyntaxError as e:
        raise CompileError(e.msg, e.lineno or 0, e.offset or 0) from None


def lower(source: str) -> tuple[Program, list[Body]]:
    prog = check_types(parse(source))
    bodies = build_mir(prog)
    check_borrows(bodies, prog.fields())
    return prog, bodies


def check(source: str) -> Program:
    return lower(source)[0]


def mir(source: str) -> str:
    return "\n\n".join(show_body(body) for body in build_mir(check_types(parse(source)))) + "\n"


def to_c(source: str) -> str:
    return generate(*lower(source))


def build(source: str, out: Path, sanitize: bool = False, count_allocs: bool = False, cc: str = "clang") -> Path:
    c_path = out.with_suffix(".c")
    c_path.write_text(to_c(source))
    flags = [*C_FLAGS, *(SANITIZE_FLAGS if sanitize else []), *(["-DTT_COUNT_ALLOCS"] if count_allocs else [])]
    cmd = [cc, *flags, str(c_path), "-o", str(out), "-lm"]
    result = subprocess.run(cmd, check=False, capture_output=True, text=True)
    if result.returncode != 0:
        raise RuntimeError(f"the C compiler rejected {c_path}:\n{result.stderr}")
    return c_path

from __future__ import annotations

from dataclasses import dataclass


@dataclass
class Instr:
    op: str
    arg: int


def run(code: list[Instr]) -> list[int]:
    stack: list[int] = []
    pc = 0
    while pc < len(code):
        at = pc
        arg = code[pc].arg
        pc += 1
        if code[at].op == "push":
            stack.append(arg)
        elif code[at].op == "add":
            b = stack.pop()
            a = stack.pop()
            stack.append(a + b)
        elif code[at].op == "dup":
            top = stack.pop()
            stack.append(top)
            stack.append(top)
        elif code[at].op == "dec":
            n = stack.pop()
            stack.append(n - 1)
        elif code[at].op == "jnz":
            if stack.pop() != 0:
                pc = arg
    return stack


def main() -> None:
    code = [
        Instr("push", 0),
        Instr("push", 5),
        Instr("dup", 0),
        Instr("push", 0),
        Instr("add", 0),
        Instr("dec", 0),
        Instr("dup", 0),
        Instr("jnz", 2),
    ]
    print(run(code))


if __name__ == "__main__":
    main()

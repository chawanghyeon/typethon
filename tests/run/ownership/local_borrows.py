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
        ins = code[pc]
        op = code[pc].op
        pc += 1
        if op == "push":
            stack.append(ins.arg)
        elif ins.op == "add":
            b = stack.pop()
            a = stack.pop()
            stack.append(a + b)
    return stack


def main() -> None:
    code = [Instr("push", 2), Instr("push", 3), Instr("add", 0)]
    print(run(code))
    first = code[0]
    print(first.op, len(first.op))
    code.append(Instr("push", 9))
    first = code[3]
    print(first.op, first.arg, len(code))


if __name__ == "__main__":
    main()

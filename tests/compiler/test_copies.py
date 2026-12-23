from support.native import GUARD

from typethon import driver
from typethon.mir.body import Assign, Body, Copy, Move, Use

PROGRAM = """def main() -> None:
    s = "a" + str(len("bc"))
    t = s
    print(t)
    u = t
    print(t, u)
"""


def operands(body: Body) -> list[Copy | Move]:
    return [
        stmt.rvalue.operand
        for block in body.blocks
        for stmt in block.statements
        if isinstance(stmt, Assign)
        and isinstance(stmt.rvalue, Use)
        and isinstance(stmt.rvalue.operand, Copy | Move)
        and body.locals[stmt.rvalue.operand.place.local].name in ("s", "t")
    ]


def test_a_str_moves_on_its_last_use_and_is_copied_when_used_again() -> None:
    _, bodies = driver.lower(PROGRAM + GUARD)
    assert [type(op) for op in operands(bodies[0])] == [Move, Copy]

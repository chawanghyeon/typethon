from support.native import GUARD

from typethon import driver
from typethon.middle.types import Kind
from typethon.mir.body import Assign, Body, Copy, Move, Use

PROGRAM = """def main() -> None:
    s = "a" + str(len("bc"))
    t = s
    print(t)
    u = t
    t = t + "d"
    v = u
    print(t, u, v)
"""


def operands(body: Body) -> list[Copy | Move]:
    return [
        stmt.rvalue.operand
        for block in body.blocks
        for stmt in block.statements
        if isinstance(stmt, Assign)
        and isinstance(stmt.rvalue, Use)
        and isinstance(stmt.rvalue.operand, Copy | Move)
        and body.locals[stmt.rvalue.operand.place.local].name in ("s", "t", "u")
    ]


def test_a_str_moves_on_its_last_use_and_is_copied_only_when_the_other_name_changes() -> None:
    _, bodies = driver.lower(PROGRAM + GUARD)
    kinds = {d.name: d.kind for d in bodies[0].locals if d.name}
    assert [type(op) for op in operands(bodies[0])] == [Move, Copy]
    assert kinds == {"s": Kind.LOCAL, "t": Kind.LOCAL, "u": Kind.LOCAL, "v": Kind.BORROW}


INDEXED = """def main() -> None:
    names = "ada bob eve".split()
    seed = 7
    for i in range(3):
        seed = (seed * 5 + 3) % 97
        name = names[(seed + i) % len(names)]
        print(name + str(i))
"""


def kinds_of_name(program: str) -> list[Kind]:
    _, bodies = driver.lower(program + GUARD)
    return [d.kind for d in bodies[0].locals if d.name == "name"]


def test_an_element_is_copied_only_when_its_list_changes_while_it_is_used() -> None:
    assert kinds_of_name(INDEXED) == [Kind.BORROW]
    grown = INDEXED.replace("        print(name", "        names.append(str(i))\n        print(name")
    assert kinds_of_name(grown) == [Kind.LOCAL]

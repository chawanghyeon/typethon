from native import GUARD

from typethon import driver
from typethon.borrowck import BorrowChecker

STEPS = 300


def long_function() -> str:
    lines = ["def main() -> None:", "    words: list[str] = []"]
    for i in range(STEPS):
        lines += [f"    x{i} = len(words) + {i}", f"    if x{i} % 3 == 0:", f'        words.append("w" + str(x{i}))']
    lines.append("    print(len(words))")
    return "\n".join(lines) + GUARD


def test_a_loan_is_forgotten_once_its_reference_is_dead() -> None:
    prog, bodies = driver.lower(long_function())
    checker = BorrowChecker(bodies[0], prog.fields())
    assert max(len(kept) for kept in checker.reach) <= 2

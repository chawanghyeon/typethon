from support.native import long_function

from typethon import driver
from typethon.mir.borrowck import BorrowChecker
from typethon.mir.summaries import Summaries

STEPS = 300


def test_a_loan_is_forgotten_once_its_reference_is_dead() -> None:
    prog, bodies = driver.lower(long_function(STEPS))
    checker = BorrowChecker(bodies[0], prog.fields(), Summaries(prog, bodies))
    assert max(len(kept) for kept in checker.reach) <= 2

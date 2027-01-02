import sys
from collections.abc import Callable

from traceback import format_exception_only
from typethon import own

__all__ = ["register"]
__lacks__ = {
    "unregister": "typethon cannot tell two function values apart; keep a flag that the function tests",
}


class Last:
    def __init__(self) -> None:
        self.calls: list[Callable[[], None]] = []
        self.is_over: bool = False


LAST: Cell[Last] = cell(Last())


@keeps_call
def register(func: own[Callable[[], None]]) -> None:
    if not LAST.at().is_over:
        LAST.at().calls.append(func)


@runs_last
def run_all() -> None:
    LAST.at().is_over = True
    while LAST.at().calls:
        call = LAST.at().calls.pop()
        try:
            call()
        except BaseException as error:
            sys.stdout.flush()
            sys.stderr.write("Exception ignored in atexit callback:\n" + "".join(format_exception_only(error)))

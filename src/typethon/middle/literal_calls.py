import ast
from collections.abc import Callable
from dataclasses import dataclass


@dataclass(frozen=True)
class LiteralCalls:
    picks: Callable[[ast.expr], bool]
    displays: frozenset[str] = frozenset()


def all_of(calls: list[LiteralCalls]) -> LiteralCalls:
    return LiteralCalls(
        lambda func: any(given.picks(func) for given in calls),
        frozenset(name for given in calls for name in given.displays),
    )

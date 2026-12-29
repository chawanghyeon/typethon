import ast
from collections.abc import Iterator

from typethon.middle.types import Type
from typethon.syntax.calls import keyword_values
from typethon.syntax.expressions import named
from typethon.typeck.filled_fields import together, told, whole_program
from typethon.typeck.param_evidence import Evidence
from typethon.typeck.state import FnCtxt


def values_given(evidence: Evidence, owner: str, order: list[str], field: str) -> Iterator[ast.expr]:
    for call in evidence.calls:
        if not named(call.func, (owner,)) or owner in evidence.local:
            continue
        if field in order[: len(call.args)]:
            yield call.args[order.index(field)]
        if field in keyword_values(call):
            yield keyword_values(call)[field]


def built_field(cx: FnCtxt, owner: str, order: list[str], field: str) -> Type | None:
    program = whole_program(cx)
    return told(together([m.type_of(value) for m in program for value in values_given(m, owner, order, field)]))

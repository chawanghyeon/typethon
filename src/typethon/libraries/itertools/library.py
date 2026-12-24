import ast
from collections.abc import Callable

from typethon.middle.library import Forms, Library, defined_in
from typethon.syntax.calls import has_keyword
from typethon.syntax.expressions import int_literal

MODULE = "itertools"
REPEAT = "repeat"
REPEATED = {2: "product_twice", 3: "product_thrice"}
REPEATED_ONCE = "`product` repeats one input as `product(xs, repeat=2)` or `product(xs, repeat=3)`"
MOST_CHAINED = 4
CHAINED = "`chain` takes up to four inputs; give more as one list to `chain.from_iterable([...])`"


def repeated_product(node: ast.Call) -> str | None:
    count = int_literal(node.keywords[0].value)
    if len(node.keywords) != 1 or len(node.args) != 1 or count is None:
        return None
    return REPEATED.get(count)


def repeats(variant: str) -> Callable[[ast.Call], bool]:
    def chosen(call: ast.Call) -> bool:
        fits = has_keyword(call, REPEAT) and repeated_product(call) == variant
        if fits:
            call.keywords = []
        return fits

    return chosen


class ItertoolsForms(Forms):
    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        if name == "chain" and len(node.args) > MOST_CHAINED:
            return self.program.refused(node, CHAINED)
        if name == "product" and has_keyword(node, REPEAT) and repeated_product(node) is None:
            return self.program.refused(node, REPEATED_ONCE)
        return None


LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    since={"batched": (3, 12)},
    overloads={
        "islice": (("islice_range", lambda c: len(c.args) >= 3),),
        "accumulate": (("accumulate_sum", lambda c: len(c.args) + len(c.keywords) == 1),),
        "zip_longest": (
            ("zip_longest_three", lambda c: len(c.args) == 3 and has_keyword(c, "fillvalue")),
            ("zip_longest_three_none", lambda c: len(c.args) == 3),
            ("zip_longest_none", lambda c: not has_keyword(c, "fillvalue")),
        ),
        "chain": (
            ("chain_three", lambda c: len(c.args) == 3),
            ("chain_four", lambda c: len(c.args) == 4),
        ),
        "groupby": (("groupby_values", lambda c: len(c.args) + len(c.keywords) == 1),),
        "product": (
            *((variant, repeats(variant)) for variant in REPEATED.values()),
            ("product_three", lambda c: len(c.args) == 3),
        ),
    },
    forms=ItertoolsForms,
)

import ast
from collections.abc import Callable

from typethon.libraries.itertools.iterators import MODULE, TEE_ONLY, Iterators
from typethon.middle.library import Forms, Library, defined_in, internal_name
from typethon.syntax.astutil import placed
from typethon.syntax.calls import called_name, called_on, has_keyword
from typethon.syntax.expressions import int_literal
from typethon.syntax.new_nodes import called

REPEAT = "repeat"
REPEATED = {2: "product_twice", 3: "product_thrice"}
REPEATED_ONCE = "`product` repeats one input as `product(xs, repeat=2)` or `product(xs, repeat=3)`"
MOST_CHAINED = 4
SLICED_WHERE_READ = (
    "`islice` takes no `enumerate`, `map`, `filter` or generator expression; slice what those read, "
    "as in `enumerate(list(islice(xs, 3)))`, or write a generator function"
)
MADE_WHERE_READ = ("enumerate", "map", "filter")
CHAINED = "`chain` takes up to four inputs; give more as one list to `chain.from_iterable([...])`"
CHECKED = {
    "combinations": ("taken",),
    "combinations_with_replacement": ("taken",),
    "permutations": ("taken_or_all",),
    "batched": ("batch_size",),
    "islice": ("islice_stop",),
}
CHECKED_BOUNDS = ("islice_bound", "islice_bound", "islice_step")
CHECKED_KEYWORDS = ("r", "n")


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


def listed(e: ast.expr) -> ast.expr:
    whole = called_on(e, "items") is not None or called_name(e) == "reversed"
    return called("list", [e], e) if whole else e


class ItertoolsForms(Forms):
    def start(self, tree: ast.Module) -> None:
        Iterators(self.program, tree).visit(tree)

    def checked(self, e: ast.expr, check: str, name: str) -> ast.expr:
        written = int_literal(e)
        if isinstance(e, ast.Starred) or (written is not None and written > 0):
            return e
        self.program.internal((MODULE, check), name)
        return placed(ast.Call(self.program.definition(e, (MODULE, check)), [e], []), e)

    def check_at_call(self, node: ast.Call, name: str) -> None:
        checks = CHECKED_BOUNDS if name == "islice" and len(node.args) > 2 else CHECKED.get(name, ())
        for i, check in enumerate(checks[: len(node.args) - 1], 1):
            node.args[i] = self.checked(node.args[i], check, name)
        for given in node.keywords:
            if checks and given.arg in CHECKED_KEYWORDS:
                given.value = self.checked(given.value, checks[0], name)

    def call(self, node: ast.Call, name: str) -> ast.expr | None:
        if name == "chain" and len(node.args) > MOST_CHAINED:
            return self.program.refused(node, CHAINED)
        if name == "product" and has_keyword(node, REPEAT) and repeated_product(node) is None:
            return self.program.refused(node, REPEATED_ONCE)
        if name == "islice" and node.args:
            if isinstance(node.args[0], ast.GeneratorExp) or called_name(node.args[0]) in MADE_WHERE_READ:
                return self.program.refused(node, SLICED_WHERE_READ)
            node.args[0] = listed(node.args[0])
        self.check_at_call(node, name)
        return None


GATHERS = (
    *("combinations", "combinations_with_replacement", "permutations"),
    *("product", "product_three", "product_twice", "product_thrice"),
)
LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    gathers=tuple(internal_name(MODULE, name) for name in GATHERS),
    since={"batched": (3, 12)},
    pure=tuple(f"{MODULE}.{name}" for name in ("accumulate", "chain", "product", "repeat")),
    only_as={"tee": TEE_ONLY},
    overloads={
        "islice": (("islice_range", lambda c: len(c.args) >= 3),),
        "accumulate": (
            ("accumulate_sum_from", lambda c: has_keyword(c, "initial") and len(c.args) + len(c.keywords) == 2),
            ("accumulate_from", lambda c: has_keyword(c, "initial")),
            ("accumulate_sum", lambda c: len(c.args) + len(c.keywords) == 1),
        ),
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
    offers=("chain.from_iterable",),
)

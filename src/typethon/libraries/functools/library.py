from typethon.libraries.functools.forms import CACHE, LRU_CACHE, MODULE, PARTIAL, FunctoolsForms
from typethon.libraries.functools.ordering import lower_total_ordering
from typethon.libraries.functools.partials import nest_partials
from typethon.middle.library import Library, Phase, Refusal, Stage, defined_in

CACHED_PROPERTY = (
    "typethon has no `functools.cached_property`: `cached_property` writes into the object when first read, "
    "which `self` cannot do"
)

WRITTEN_FIRST = "write `@property`, or give the field its value in `__init__`"

LIBRARY = Library(
    MODULE,
    sources=defined_in(MODULE),
    overloads={"reduce": (("reduce_with_initial", lambda c: len(c.args) + len(c.keywords) == 3),)},
    only_as={
        CACHE: "as the decorator `@cache` of a function at the top of the module",
        LRU_CACHE: "as the decorator `@lru_cache` of a function at the top of the module",
        PARTIAL: "as a call such as `partial(f, 1)`, which becomes the function it means",
    },
    refused={"functools.cached_property": Refusal(CACHED_PROPERTY, WRITTEN_FIRST)},
    forms=FunctoolsForms,
    pure=(f"{MODULE}.{PARTIAL}",),
    wrapper_mark=(MODULE, "wraps"),
    stages=(
        Stage(Phase.DECORATED, lambda tree, given: lower_total_ordering(tree, given.errors)),
        Stage(Phase.DECORATED, lambda tree, given: nest_partials(tree, given.errors, given.executable)),
    ),
)

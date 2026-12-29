import math
from functools import partial

from typethon.libraries.math.check import LISTS, ROUNDING, SPREAD, typed
from typethon.libraries.math.emit import written
from typethon.libraries.math.forms import list_the_items
from typethon.libraries.math.table import ARITIES, CALLS
from typethon.middle.library import Derived, Library, Phase, Refusal, Stage
from typethon.middle.types import FLOAT, INT, Type

GAMMA = "CPython computes it with its own Lanczos approximation, whose digits the C library does not give"
FIXED: dict[str, Type] = {**dict.fromkeys(ROUNDING, INT), "hypot": FLOAT, "fsum": FLOAT, "dist": FLOAT}
NAMES = (*ARITIES, *LISTS, *ROUNDING, "hypot")


def entry(name: str) -> Derived:
    given = {(call.floats, call.result) for (other, _), call in CALLS.items() if other == name}
    floats, result = given.pop() if len(given) == 1 else (True, FIXED.get(name))
    takes = (FLOAT if floats else INT,) * max(ARITIES.get(name, ()), default=0)
    return Derived(partial(written, name), partial(typed, name), takes=takes, gives=result)


LIBRARY = Library(
    name="math",
    module=True,
    stages=(Stage(Phase.DECORATED, list_the_items),),
    derived={f"math.{name}": entry(name) for name in NAMES}
    | {f"math.{name}": Derived(partial(written, name)) for name in SPREAD.values()},
    constants={
        "math.pi": math.pi,
        "math.e": math.e,
        "math.tau": math.tau,
        "math.inf": math.inf,
        "math.nan": math.nan,
    },
    pure=tuple(f"math.{name}" for name in NAMES),
    refused={"math.gamma": Refusal(GAMMA), "math.lgamma": Refusal(GAMMA)},
)

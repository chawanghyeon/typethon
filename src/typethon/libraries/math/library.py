import math
from functools import partial

from typethon.libraries.math.check import LISTS, ROUNDING, typed
from typethon.libraries.math.emit import written
from typethon.libraries.math.forms import list_the_items
from typethon.libraries.math.table import ARITIES
from typethon.middle.library import Derived, Library, Phase, Refusal, Stage

GAMMA = "CPython computes it with its own Lanczos approximation, whose digits the C library does not give"
NAMES = (*ARITIES, *LISTS, *ROUNDING, "hypot")
LIBRARY = Library(
    name="math",
    module=True,
    stages=(Stage(Phase.DECORATED, list_the_items),),
    derived={f"math.{name}": Derived(partial(written, name), partial(typed, name)) for name in NAMES},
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

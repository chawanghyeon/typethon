from dataclasses import replace

from typethon.libraries.entries import LISTED, Maybe, arg, entries, entry
from typethon.libraries.random.era import ERA
from typethon.libraries.random.objects import MEMBERS, lower_random
from typethon.libraries.random.picks import lower
from typethon.middle.library import Header, Library, Phase, Stage, visiting
from typethon.middle.limits import LEAST, MOST, TOO_LARGE, Limit
from typethon.middle.types import BYTES, FLOAT, INT, NONE, ListT, Mode
from typethon.middle.version import PYTHON

NUMBER = (INT, FLOAT)
AS_C_INT = Limit("int64_t", LEAST // 8, MOST // 8, TOO_LARGE, TOO_LARGE)
AS_SIZE = Limit("int64_t", -(2**60), 2**60 - 1, "int too big to convert", "int too big to convert")
AS_BITS = Limit("int64_t", -(2**63), 2**61 - 1, TOO_LARGE, "Python int too large for C uint64_t")
COUNT = arg("n", INT, limit=AS_C_INT if PYTHON < 313 else AS_SIZE if PYTHON < 314 else AS_BITS)
MU = arg("mu", *NUMBER, default="0.0")
SIGMA = arg("sigma", *NUMBER, default="1.0")
WEIGHTS = arg("weights", ListT(INT), ListT(FLOAT))
LOW = arg("low", *NUMBER)
HIGH = arg("high", *NUMBER)
MODE = arg("mode", *NUMBER)
RANGE = f"tt_rng_randrange(tt_rng_global(), {{0}}, {{1}}, {{2}}, {ERA}, {{line}})"
RANDOM = "system/random.h"
TABLE = {
    "random.seed/0": entry(NONE, "tt_rng_reseed(tt_rng_global())"),
    "random.seed/1": replace(
        entry(NONE, "tt_rng_seed(tt_rng_global(), {0})", arg("a", INT, maybe=True)),
        given_none=Maybe(NONE, "({0}.has ? tt_rng_seed(tt_rng_global(), {0}.val) : tt_rng_reseed(tt_rng_global()))"),
    ),
    "random.random": entry(FLOAT, "tt_rng_random(tt_rng_global())"),
    "random.getrandbits": entry(INT, "tt_rng_getrandbits(tt_rng_global(), {0}, {line})", arg("k", INT)),
    "random.randrange/1": entry(INT, "tt_rng_randstop(tt_rng_global(), {0}, {line})", arg("stop", INT)),
    "random.randrange/2": entry(
        INT, f"tt_rng_randrange(tt_rng_global(), {{0}}, {{1}}, 1, {ERA}, {{line}})", arg("start", INT), arg("stop", INT)
    ),
    "random.randrange/3": entry(INT, RANGE, arg("start", INT), arg("stop", INT), arg("step", INT)),
    "random.randint": entry(
        INT, f"tt_rng_randint(tt_rng_global(), {{0}}, {{1}}, {ERA}, {{line}})", arg("a", INT), arg("b", INT)
    ),
    "random.uniform": entry(FLOAT, "tt_rng_uniform(tt_rng_global(), {0}, {1})", arg("a", *NUMBER), arg("b", *NUMBER)),
    "random.gauss": entry(FLOAT, "tt_rng_gauss(tt_rng_global(), {0}, {1})", MU, SIGMA),
    "random.normalvariate": entry(FLOAT, "tt_rng_normalvariate(tt_rng_global(), {0}, {1})", MU, SIGMA),
    "random.expovariate": entry(
        FLOAT, f"tt_rng_expovariate(tt_rng_global(), {{0}}, {ERA}, {{line}})", arg("lambd", *NUMBER, default="1.0")
    ),
    "random.gammavariate": entry(
        FLOAT, "tt_rng_gammavariate(tt_rng_global(), {0}, {1}, {line})", arg("alpha", *NUMBER), arg("beta", *NUMBER)
    ),
    "random.betavariate": entry(
        FLOAT, "tt_rng_betavariate(tt_rng_global(), {0}, {1}, {line})", arg("alpha", *NUMBER), arg("beta", *NUMBER)
    ),
    "random.randbytes": entry(BYTES, "tt_rng_randbytes(tt_rng_global(), {0}, {line})", COUNT),
    "random.triangular/0": entry(FLOAT, "tt_rng_sloped(tt_rng_global(), 0.0, 1.0, 0.5)"),
    "random.triangular/1": entry(FLOAT, "tt_rng_sloped(tt_rng_global(), {0}, 1.0, 0.5)", LOW),
    "random.triangular/2": entry(FLOAT, "tt_rng_sloped(tt_rng_global(), {0}, {1}, 0.5)", LOW, HIGH),
    "random.triangular/3": entry(FLOAT, "tt_rng_triangular(tt_rng_global(), {0}, {1}, {2})", LOW, HIGH, MODE),
    "random.$choose": entry(INT, "tt_rng_choose(tt_rng_global(), {0}, {line})", arg("n", INT)),
    "random.$draws": entry(
        INT,
        "tt_draws_{m}({1}, {0}, {2}, {line})",
        arg("n", INT),
        WEIGHTS,
        arg("k", INT),
        label="`random.choices`",
    ),
    "random.$weighted": entry(INT, "tt_weighted_{m}(tt_rng_global(), {0})", WEIGHTS),
    "random.choice": replace(
        entry("item", "tt_choice_{m}(tt_rng_global(), {0}, {line})", arg("seq", LISTED)), unshared=True
    ),
    "random.shuffle": entry(NONE, "tt_shuffle_{m}(tt_rng_global(), {0})", arg("x", LISTED, mode=Mode.INOUT)),
    "random.sample": replace(
        entry(LISTED, "tt_sample_{m}(tt_rng_global(), {0}, {1}, {line})", arg("population", LISTED), arg("k", INT)),
        unshared=True,
    ),
}
LIBRARY = Library(
    name="random",
    module=True,
    derived=entries(TABLE, RANDOM),
    headers=(Header(RANDOM),),
    lower=lambda given: visiting(lower(given)),
    rewritten={"random": (*MEMBERS, "choices")},
    stages=(Stage(Phase.DECORATED, lambda tree, given: lower_random(tree, given.errors)),),
    writes=("_random_*",),
)

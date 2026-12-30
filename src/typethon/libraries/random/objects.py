import ast

from typethon.diagnostics.errors import Diagnostics
from typethon.libraries.random.era import ERA
from typethon.middle.natives import built
from typethon.middle.version import PYTHON
from typethon.syntax.astutil import anchor_of
from typethon.syntax.import_forms import reads_module, rewrites_module
from typethon.syntax.imports import imports_whole
from typethon.syntax.new_nodes import loaded, module_import
from typethon.syntax.statements import after_imports
from typethon.syntax.walk import Transformer

CLASS = "_random_Random"
NEGATIVE_BITS = "number of bits must be non-negative" if PYTHON < 314 else "Cannot convert negative int"
MEMBERS = ("Random", "SystemRandom")
HEADER = """
from collections.abc import Sequence
from typing import Self, TypeVar
from typethon import inout

_random_T = TypeVar("_random_T")
"""
SOURCE = """
class _random_Random:
    def __init__(self, x: int | None = None) -> None:
        self.ttw__mt: list[int] = [0 for _ in range(624)]
        self.ttw__pos: int = 624
        self.ttw__has_gauss: bool = False
        self.gauss_next: float = 0.0
        self.seed(x)

    def seed(self: inout[Self], a: int | None = None) -> None:
        if a is None:
            self.ttw__seed_by_key([random.getrandbits(32), random.getrandbits(30)])
        else:
            low = a & 4294967295
            high = (a >> 32) & 4294967295
            if a < 0:
                high = (high ^ 4294967295) + (1 if low == 0 else 0)
                low = -low & 4294967295
            self.ttw__seed_by_key([low, high] if high != 0 else [low])
        self.ttw__has_gauss = False

    def ttw__seed_by_key(self: inout[Self], key: list[int]) -> None:
        self.ttw__mt[0] = 19650218
        for i in range(1, 624):
            p = self.ttw__mt[i - 1]
            self.ttw__mt[i] = (1812433253 * (p ^ (p >> 30)) + i) & 4294967295
        n = len(key)
        i = 1
        j = 0
        k = 624 if n < 624 else n
        while k > 0:
            p = self.ttw__mt[i - 1]
            self.ttw__mt[i] = ((self.ttw__mt[i] ^ ((p ^ (p >> 30)) * 1664525)) + key[j] + j) & 4294967295
            i += 1
            j += 1
            if i >= 624:
                self.ttw__mt[0] = self.ttw__mt[623]
                i = 1
            if j >= n:
                j = 0
            k -= 1
        k = 623
        while k > 0:
            p = self.ttw__mt[i - 1]
            self.ttw__mt[i] = ((self.ttw__mt[i] ^ ((p ^ (p >> 30)) * 1566083941)) - i) & 4294967295
            i += 1
            if i >= 624:
                self.ttw__mt[0] = self.ttw__mt[623]
                i = 1
            k -= 1
        self.ttw__mt[0] = 2147483648
        self.ttw__pos = 624

    def ttw__twist(self, a: int, b: int) -> int:
        y = (self.ttw__mt[a] & 2147483648) | (self.ttw__mt[b] & 2147483647)
        return (y >> 1) ^ (2567483615 if (y & 1) != 0 else 0)

    def ttw__next32(self: inout[Self]) -> int:
        if self.ttw__pos >= 624:
            for kk in range(227):
                self.ttw__mt[kk] = self.ttw__mt[kk + 397] ^ self.ttw__twist(kk, kk + 1)
            for kk in range(227, 623):
                self.ttw__mt[kk] = self.ttw__mt[kk - 227] ^ self.ttw__twist(kk, kk + 1)
            self.ttw__mt[623] = self.ttw__mt[396] ^ self.ttw__twist(623, 0)
            self.ttw__pos = 0
        y = self.ttw__mt[self.ttw__pos]
        self.ttw__pos += 1
        y = y ^ (y >> 11)
        y = y ^ ((y << 7) & 2636928640)
        y = y ^ ((y << 15) & 4022730752)
        y = y ^ (y >> 18)
        return y

    def random(self: inout[Self]) -> float:
        a = self.ttw__next32() >> 5
        b = self.ttw__next32() >> 6
        return (float(a) * 67108864.0 + float(b)) * (1.0 / 9007199254740992.0)

    def ttw__bits(self: inout[Self], k: int) -> int:
        if k <= 32:
            return self.ttw__next32() >> (32 - k)
        low = self.ttw__next32()
        high = self.ttw__next32() >> (64 - k)
        return low | (high << 32)

    def getrandbits(self: inout[Self], k: int) -> int:
        if k < 0:
            raise ValueError("@NEGATIVE_BITS@")
        if k > 63:
            big = 4611686018427387904
            return big * k
        if k == 0:
            return 0
        return self.ttw__bits(k)

    def ttw__below(self: inout[Self], n: int) -> int:
        k = 0
        t = n
        while t > 0:
            t = t >> 1
            k += 1
        r = self.ttw__bits(k)
        while r >= n:
            r = self.ttw__bits(k)
        return r

    def randrange(self: inout[Self], start: int, stop: int | None = None, step: int = 1) -> int:
        if stop is None:
            if step != 1:
                raise TypeError("Missing a non-None stop argument")
            if start > 0:
                return self.ttw__below(start)
            raise ValueError("empty range for randrange()")
        width = stop - start
        if step == 1:
            if width > 0:
                return start + self.ttw__below(width)
            @STEP_ONE@
        if step == 0:
            raise ValueError("zero step for randrange()")
        t = width + (step - 1 if step > 0 else step + 1)
        n = t // step
        if n <= 0:
            @STEP_MANY@
        return start + step * self.ttw__below(n)

    def randint(self: inout[Self], a: int, b: int) -> int:
        @RANDINT@
        return self.randrange(a, b + 1)

    def uniform(self: inout[Self], a: float, b: float) -> float:
        return a + (b - a) * self.random()

    def gauss(self: inout[Self], mu: float = 0.0, sigma: float = 1.0) -> float:
        z = 0.0
        if self.ttw__has_gauss:
            z = self.gauss_next
            self.ttw__has_gauss = False
        else:
            x2pi = self.random() * 6.283185307179586
            g2rad = math.sqrt(-2.0 * math.log(1.0 - self.random()))
            z = math.cos(x2pi) * g2rad
            self.gauss_next = math.sin(x2pi) * g2rad
            self.ttw__has_gauss = True
        return mu + z * sigma

    def choice(self: inout[Self], seq: Sequence[_random_T]) -> _random_T:
        if len(seq) == 0:
            raise IndexError("Cannot choose from an empty sequence")
        return seq[self.ttw__below(len(seq))]

    def shuffle(self: inout[Self], x: inout[list[_random_T]]) -> None:
        for i in range(len(x) - 1, 0, -1):
            j = self.ttw__below(i + 1)
            x[i], x[j] = x[j], x[i]

    def ttw__picks(self: inout[Self], n: int, k: int) -> list[int]:
        setsize = 21
        if k > 5:
            setsize += 1 << (2 * math.ceil(math.log(float(k * 3)) / math.log(4.0)))
        out: list[int] = []
        if n <= setsize:
            pool = [i for i in range(n)]
            for i in range(k):
                j = self.ttw__below(n - i)
                out.append(pool[j])
                pool[j] = pool[n - i - 1]
            return out
        seen: set[int] = set()
        for _ in range(k):
            j = self.ttw__below(n)
            while j in seen:
                j = self.ttw__below(n)
            seen.add(j)
            out.append(j)
        return out

    def sample(self: inout[Self], population: Sequence[_random_T], k: int) -> list[_random_T]:
        if k < 0 or k > len(population):
            raise ValueError("Sample larger than population or is negative")
        return [population[i] for i in self.ttw__picks(len(population), k)]

    def ttw__weighted(self: inout[Self], n: int, weights: list[float], k: int) -> list[int]:
        sums: list[float] = []
        total = 0.0
        for weight in weights:
            total += weight
            sums.append(total)
        if len(sums) != n:
            raise ValueError("The number of weights does not match the population")
        if n == 0:
            raise IndexError("list index out of range")
        if total <= 0.0:
            raise ValueError("Total of weights must be greater than zero")
        if not math.isfinite(total):
            raise ValueError("Total of weights must be finite")
        out: list[int] = []
        for _ in range(k):
            x = self.random() * total
            low, high = 0, n - 1
            while low < high:
                middle = (low + high) // 2
                if x < sums[middle]:
                    high = middle
                else:
                    low = middle + 1
            out.append(low)
        return out

    def choices(
        self: inout[Self], population: Sequence[_random_T], weights: list[float] | None = None, *, k: int = 1
    ) -> list[_random_T]:
        if weights is not None:
            return [population[i] for i in self.ttw__weighted(len(population), weights, k)]
        n = float(len(population))
        return [population[int(self.random() * n)] for _ in range(k)]
"""
EMPTY = 'raise ValueError(f"empty range in randrange({start}, {stop}'
STEP_ONE = EMPTY + ')")' if ERA > 0 else 'raise ValueError(f"empty range for randrange() ({start}, {stop}, {width})")'
STEP_MANY = EMPTY + ', {step})")' if ERA > 0 else 'raise ValueError("empty range for randrange()")'

RANDINT = 'if b < a:\n            raise ValueError(f"empty range in randint({a}, {b})")' if ERA > 1 else "pass"
SUBCLASS = "a class that inherits `random.Random` is not supported"
UNSEEDED = (
    "`random.SystemRandom` reads the operating system's entropy for every number, and typethon has `secrets` for that"
)


class Replaced(Transformer):
    def __init__(self, errors: Diagnostics) -> None:
        self.errors = errors
        self.used = False

    def visit_ClassDef(self, node: ast.ClassDef) -> ast.ClassDef:
        for base in node.bases:
            if isinstance(base, ast.Attribute) and reads_module(base.value, "random"):
                self.errors.unsupported(base, SUBCLASS, "hold a `random.Random` in a field")
        self.generic_visit(node)
        return node

    def visit_Attribute(self, node: ast.Attribute) -> ast.expr:
        if not (reads_module(node.value, "random") and node.attr in MEMBERS):
            self.generic_visit(node)
            return node
        if node.attr == "SystemRandom":
            self.errors.unsupported(node, UNSEEDED, "use `secrets.randbelow` or `secrets.choice`")
            return node
        self.used = True
        return loaded(CLASS, node)


def lower_random(tree: ast.Module, errors: Diagnostics) -> None:
    replaced = Replaced(errors)
    if not rewrites_module(tree, "random", MEMBERS, replaced, errors) or not replaced.used:
        return
    errors.shown[CLASS] = "random.Random"
    anchor = anchor_of(tree.body)
    source = SOURCE.replace("@STEP_ONE@", STEP_ONE).replace("@STEP_MANY@", STEP_MANY).replace("@RANDINT@", RANDINT)
    source = source.replace("@NEGATIVE_BITS@", NEGATIVE_BITS)
    imports = [module_import("math", anchor)] if not imports_whole(tree, "math") else []
    at = after_imports(tree.body)
    tree.body[at:at] = [*imports, *built(HEADER + source, anchor)]

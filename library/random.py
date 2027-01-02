from collections.abc import Iterable, Sequence
from itertools import accumulate
from math import ceil, cos, exp, isfinite, log, pi, sin, sqrt
from typing import Self

from typethon import borrow, inout

__all__ = [
    "Random",
    "betavariate",
    "choice",
    "choices",
    "expovariate",
    "gammavariate",
    "gauss",
    "getrandbits",
    "normalvariate",
    "randbytes",
    "randint",
    "random",
    "randrange",
    "sample",
    "seed",
    "shuffle",
    "triangular",
    "uniform",
]
__lacks__ = {
    "SystemRandom": "use `secrets.randbelow` or `secrets.choice`, which read the entropy of the system",
    "getstate": "keep a `random.Random`, whose copy goes on from the same state",
    "setstate": "keep a `random.Random`, whose copy goes on from the same state",
}

WORDS = 624
LOW = 0xFFFFFFFF


def entropy() -> int: ...


class Random:
    def __init__(self, x: int | None = None) -> None:
        self.words: list[int] = [0] * WORDS
        self.at: int = WORDS
        self.kept: float | None = None
        self.seed(x)

    def seed(self: inout[Self], a: int | None = None) -> None:
        self.kept = None
        given = entropy() if a is None else a
        low, high = given & LOW, (given >> 32) & LOW
        if given < 0:
            high = (high ^ LOW) + (1 if low == 0 else 0)
            low = -low & LOW
        self.begin([low, high] if high > 0 else [low])

    @inner
    def begin(self: inout[Self], key: list[int]) -> None:
        self.words[0] = 19650218
        for at in range(1, WORDS):
            self.words[at] = (self.before(at, 1812433253) + at) & LOW
        at, turn = 1, 0
        for _ in range(WORDS):
            self.words[at] = ((self.words[at] ^ self.before(at, 1664525)) + key[turn] + turn) & LOW
            at = self.after(at)
            turn = (turn + 1) % len(key)
        for _ in range(WORDS - 1):
            self.words[at] = ((self.words[at] ^ self.before(at, 1566083941)) - at) & LOW
            at = self.after(at)
        self.words[0] = 0x80000000
        self.at = WORDS

    @inner
    def before(self, at: int, by: int) -> int:
        word = self.words[at - 1]
        return ((word ^ (word >> 30)) * by) & LOW

    @inner
    def after(self: inout[Self], at: int) -> int:
        if at + 1 < WORDS:
            return at + 1
        self.words[0] = self.words[WORDS - 1]
        return 1

    @inner
    def twist(self: inout[Self], at: int, far: int, after: int) -> None:
        mixed = (self.words[at] & 0x80000000) | (self.words[after] & 0x7FFFFFFF)
        self.words[at] = self.words[far] ^ (mixed >> 1) ^ (0x9908B0DF if mixed & 1 else 0)

    @inner
    def refill(self: inout[Self]) -> None:
        for at in range(227):
            self.twist(at, at + 397, at + 1)
        for at in range(227, WORDS - 1):
            self.twist(at, at - 227, at + 1)
        self.twist(WORDS - 1, 396, 0)
        self.at = 0

    @inner
    def word(self: inout[Self]) -> int:
        if self.at >= WORDS:
            self.refill()
        word = self.words[self.at]
        self.at += 1
        word ^= word >> 11
        word ^= (word << 7) & 0x9D2C5680
        word ^= (word << 15) & 0xEFC60000
        return word ^ (word >> 18)

    @inner
    def bits(self: inout[Self], count: int) -> int:
        if count <= 32:
            return self.word() >> (32 - count)
        low = self.word()
        return low | ((self.word() >> (64 - count)) << 32)

    @inner
    def below(self: inout[Self], most: int) -> int:
        count = most.bit_length()
        found = self.bits(count)
        while found >= most:
            found = self.bits(count)
        return found

    def random(self: inout[Self]) -> float:
        high = self.word() >> 5
        low = self.word() >> 6
        return (high * 67108864.0 + low) * (1.0 / 9007199254740992.0)

    def getrandbits(self: inout[Self], k: int) -> int:
        if k < 0:
            raise ValueError("Cannot convert negative int")
        if k > 63:
            raise OverflowError("integer overflow")
        return self.bits(k) if k > 0 else 0

    def randbytes(self: inout[Self], n: int) -> bytes:
        if n < 0:
            raise ValueError("Cannot convert negative int")
        made = bytearray()
        for at in range(0, n, 4):
            count = min(n - at, 4)
            word = self.word() >> (32 - 8 * count)
            for _ in range(count):
                made.append(word & 0xFF)
                word >>= 8
        return made.__bytes__()

    def randrange__1(self: inout[Self], start: int) -> int:
        if start <= 0:
            raise ValueError("empty range for randrange()")
        return self.below(start)

    def randrange(self: inout[Self], start: int, stop: int, step: int = 1) -> int:
        width = stop - start
        if step == 1:
            if width <= 0:
                raise ValueError(f"empty range in randrange({start}, {stop})")
            return start + self.below(width)
        if step == 0:
            raise ValueError("zero step for randrange()")
        count = (width + (step - 1 if step > 0 else step + 1)) // step
        if count <= 0:
            raise ValueError(f"empty range in randrange({start}, {stop}, {step})")
        return start + step * self.below(count)

    def randint(self: inout[Self], a: int, b: int) -> int:
        if b < a:
            raise ValueError(f"empty range in randint({a}, {b})")
        return a + self.below(b - a + 1)

    @inner
    def spot(self: inout[Self], count: int) -> int:
        if count < 1:
            raise IndexError("Cannot choose from an empty sequence")
        return self.below(count)

    def choice[T](self: inout[Self], seq: Sequence[T]) -> borrow[T]:
        return seq[self.spot(len(seq))]

    def shuffle[T](self: inout[Self], x: inout[list[T]]) -> None:
        for at in range(len(x) - 1, 0, -1):
            other = self.below(at + 1)
            x[at], x[other] = x[other], x[at]

    @inner
    def picks(self: inout[Self], count: int, k: int) -> list[int]:
        if not 0 <= k <= count:
            raise ValueError("Sample larger than population or is negative")
        most = 21 + (4 ** ceil(log(k * 3) / log(4)) if k > 5 else 0)
        if count <= most:
            return self.picks_of_pool(count, k)
        seen: set[int] = set()
        made: list[int] = []
        while len(made) < k:
            found = self.below(count)
            if found not in seen:
                seen.add(found)
                made.append(found)
        return made

    @inner
    def picks_of_pool(self: inout[Self], count: int, k: int) -> list[int]:
        pool = list(range(count))
        made: list[int] = []
        for at in range(k):
            found = self.below(count - at)
            made.append(pool[found])
            pool[found] = pool[count - at - 1]
        return made

    @shares
    def sample[T](self: inout[Self], population: Sequence[T], k: int) -> list[Lent[T]]:
        return [population[at] for at in self.picks(len(population), k)]

    @inner
    def draws(self: inout[Self], sums: list[float], count: int, k: int) -> list[int]:
        if len(sums) != count:
            raise ValueError("The number of weights does not match the population")
        if not sums:
            raise IndexError("list index out of range")
        total = sums[-1]
        if total <= 0.0:
            raise ValueError("Total of weights must be greater than zero")
        if not isfinite(total):
            raise ValueError("Total of weights must be finite")
        made: list[int] = []
        for _ in range(k):
            wanted = self.random() * total
            low, high = 0, count - 1
            while low < high:
                mid = (low + high) // 2
                if wanted < sums[mid]:
                    high = mid
                else:
                    low = mid + 1
            made.append(low)
        return made

    @shares
    def choices[T](self: inout[Self], population: Sequence[T], *, weights: None = None, cum_weights: None = None, k: int = 1) -> list[Lent[T]]:
        count = float(len(population))
        return [population[int(self.random() * count)] for _ in range(k)]

    @shares
    def choices__2[T, W: (int, float)](self: inout[Self], population: Sequence[T], weights: Iterable[W], *, k: int = 1) -> list[Lent[T]]:
        picks = self.draws([float(one) for one in accumulate(weights)], len(population), k)
        return [population[at] for at in picks]

    @shares
    def choices__2_k[T, W: (int, float)](
        self: inout[Self], population: Sequence[T], weights: Iterable[W], *, k: int
    ) -> list[Lent[T]]:
        return self.choices__2(population, weights, k=k)

    @shares
    def choices__weights[T, W: (int, float)](self: inout[Self], population: Sequence[T], *, weights: Iterable[W], k: int = 1) -> list[Lent[T]]:
        return self.choices__2(population, weights, k=k)

    @shares
    def choices__cum_weights[T, W: (int, float)](
        self: inout[Self], population: Sequence[T], *, cum_weights: Iterable[W], k: int = 1
    ) -> list[Lent[T]]:
        return [population[at] for at in self.draws([float(one) for one in cum_weights], len(population), k)]

    def uniform(self: inout[Self], a: int | float, b: int | float) -> float:
        return float(a) + (float(b) - float(a)) * self.random()

    def triangular(self: inout[Self], low: int | float = 0.0, high: int | float = 1.0, mode: int | float | None = None) -> float:
        drawn, least, most = self.random(), float(low), float(high)
        if most == least:
            return least
        part = 0.5 if mode is None else (float(mode) - least) / (most - least)
        if drawn > part:
            return most + (least - most) * sqrt((1.0 - drawn) * (1.0 - part))
        return least + (most - least) * sqrt(drawn * part)

    def gauss(self: inout[Self], mu: int | float = 0.0, sigma: int | float = 1.0) -> float:
        drawn = self.kept
        self.kept = None
        if drawn is None:
            turn = self.random() * 2.0 * pi
            far = sqrt(-2.0 * log(1.0 - self.random()))
            drawn = cos(turn) * far
            self.kept = sin(turn) * far
        return float(mu) + drawn * float(sigma)

    def normalvariate(self: inout[Self], mu: int | float = 0.0, sigma: int | float = 1.0) -> float:
        magic = 4.0 * exp(-0.5) / sqrt(2.0)
        while True:
            one = self.random()
            two = 1.0 - self.random()
            drawn = magic * (one - 0.5) / two
            if drawn * drawn / 4.0 <= -log(two):
                return float(mu) + drawn * float(sigma)

    def expovariate(self: inout[Self], lambd: int | float = 1.0) -> float:
        return -log(1.0 - self.random()) / float(lambd)

    def gammavariate(self: inout[Self], alpha: int | float, beta: int | float) -> float:
        shape, scale = float(alpha), float(beta)
        if shape <= 0.0 or scale <= 0.0:
            raise ValueError("gammavariate: alpha and beta must be > 0.0")
        if shape > 1.0:
            return self.gamma_large(shape) * scale
        if shape == 1.0:
            return -log(1.0 - self.random()) * scale
        return self.gamma_small(shape) * scale

    @inner
    def gamma_large(self: inout[Self], alpha: float) -> float:
        spread = sqrt(2.0 * alpha - 1.0)
        base = alpha - log(4.0)
        while True:
            one = self.random()
            if not 1e-7 < one < 0.9999999:
                continue
            two = 1.0 - self.random()
            power = log(one / (1.0 - one)) / spread
            drawn = alpha * exp(power)
            bound = one * one * two
            rest = base + (alpha + spread) * power - drawn
            if rest + 1.0 + log(4.5) - 4.5 * bound >= 0.0 or rest >= log(bound):
                return drawn

    @inner
    def gamma_small(self: inout[Self], alpha: float) -> float:
        whole = (exp(1.0) + alpha) / exp(1.0)
        while True:
            part = whole * self.random()
            drawn = part ** (1.0 / alpha) if part <= 1.0 else -log((whole - part) / alpha)
            bound = self.random()
            if bound <= (drawn ** (alpha - 1.0) if part > 1.0 else exp(-drawn)):
                return drawn

    def betavariate(self: inout[Self], alpha: int | float, beta: int | float) -> float:
        one = self.gammavariate(alpha, 1.0)
        return one / (one + self.gammavariate(beta, 1.0)) if one else 0.0


SHARED: Random = Random()


def seed(a: int | None = None) -> None:
    global SHARED
    SHARED.seed(a)


def random() -> float:
    global SHARED
    return SHARED.random()


def getrandbits(k: int) -> int:
    global SHARED
    return SHARED.getrandbits(k)


def randbytes(n: int) -> bytes:
    global SHARED
    return SHARED.randbytes(n)


def randrange__1(start: int) -> int:
    global SHARED
    return SHARED.randrange__1(start)


def randrange(start: int, stop: int, step: int = 1) -> int:
    global SHARED
    return SHARED.randrange(start, stop, step)


def randint(a: int, b: int) -> int:
    global SHARED
    return SHARED.randint(a, b)


def choice[T](seq: Sequence[T]) -> borrow[T]:
    global SHARED
    return SHARED.choice(seq)


def shuffle[T](x: inout[list[T]]) -> None:
    global SHARED
    SHARED.shuffle(x)


@shares
def sample[T](population: Sequence[T], k: int) -> list[Lent[T]]:
    global SHARED
    return SHARED.sample(population, k)


@shares
def choices[T](population: Sequence[T], *, weights: None = None, cum_weights: None = None, k: int = 1) -> list[Lent[T]]:
    global SHARED
    return SHARED.choices(population, k=k)


@shares
def choices__2[T, W: (int, float)](population: Sequence[T], weights: Iterable[W], *, k: int = 1) -> list[Lent[T]]:
    global SHARED
    return SHARED.choices__2(population, weights, k=k)


@shares
def choices__2_k[T, W: (int, float)](population: Sequence[T], weights: Iterable[W], *, k: int) -> list[Lent[T]]:
    return choices__2(population, weights, k=k)


@shares
def choices__weights[T, W: (int, float)](population: Sequence[T], *, weights: Iterable[W], k: int = 1) -> list[Lent[T]]:
    global SHARED
    return SHARED.choices__weights(population, weights=weights, k=k)


@shares
def choices__cum_weights[T, W: (int, float)](population: Sequence[T], *, cum_weights: Iterable[W], k: int = 1) -> list[Lent[T]]:
    global SHARED
    return SHARED.choices__cum_weights(population, cum_weights=cum_weights, k=k)


def uniform(a: int | float, b: int | float) -> float:
    global SHARED
    return SHARED.uniform(a, b)


def triangular(low: int | float = 0.0, high: int | float = 1.0, mode: int | float | None = None) -> float:
    global SHARED
    return SHARED.triangular(low, high, mode)


def gauss(mu: int | float = 0.0, sigma: int | float = 1.0) -> float:
    global SHARED
    return SHARED.gauss(mu, sigma)


def normalvariate(mu: int | float = 0.0, sigma: int | float = 1.0) -> float:
    global SHARED
    return SHARED.normalvariate(mu, sigma)


def expovariate(lambd: int | float = 1.0) -> float:
    global SHARED
    return SHARED.expovariate(lambd)


def gammavariate(alpha: int | float, beta: int | float) -> float:
    global SHARED
    return SHARED.gammavariate(alpha, beta)


def betavariate(alpha: int | float, beta: int | float) -> float:
    global SHARED
    return SHARED.betavariate(alpha, beta)

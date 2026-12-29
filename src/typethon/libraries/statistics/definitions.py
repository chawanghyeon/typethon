from __future__ import annotations

import math
from collections.abc import Collection
from typing import Final, TypeVar

T = TypeVar("T")
PYTHON: Final = 311
SPARE_BITS: Final = 64


class StatisticsError(ValueError):
    pass


def exact_sum(data: Collection[float]) -> float:
    return math.fsum(data)


def fmean(data: Collection[float]) -> float:
    if len(data) == 0:
        raise StatisticsError("fmean requires at least one data point")
    return exact_sum(data) / len(data)


def mean(data: Collection[float]) -> float:
    if len(data) == 0:
        raise StatisticsError("mean requires at least one data point")
    total = exact_sum(data)
    if math.isfinite(total):
        return total / len(data)
    return math.ldexp(exact_sum([math.ldexp(x, -SPARE_BITS) for x in data]) / len(data), SPARE_BITS)


def median(data: Collection[float]) -> float:
    if len(data) == 0:
        raise StatisticsError("no median for empty data")
    ordered = sorted(data)
    n = len(ordered)
    if n % 2 == 1:
        return ordered[n // 2]
    return (ordered[n // 2 - 1] + ordered[n // 2]) / 2


def median_low(data: Collection[float]) -> float:
    if len(data) == 0:
        raise StatisticsError("no median for empty data")
    ordered = sorted(data)
    n = len(ordered)
    return ordered[n // 2] if n % 2 == 1 else ordered[n // 2 - 1]


def median_high(data: Collection[float]) -> float:
    if len(data) == 0:
        raise StatisticsError("no median for empty data")
    return sorted(data)[len(data) // 2]


def mode(data: Collection[T]) -> T:
    if len(data) == 0:
        raise StatisticsError("no mode for empty data")
    counts: dict[T, int] = {}
    for x in data:
        counts[x] = counts.get(x, 0) + 1
    best = 0
    for key in counts:
        best = max(best, counts[key])
    for key in counts:
        if counts[key] == best:
            return key
    raise StatisticsError("no mode for empty data")


def multimode(data: Collection[T]) -> list[T]:
    counts: dict[T, int] = {}
    for x in data:
        counts[x] = counts.get(x, 0) + 1
    best = 0
    for key in counts:
        best = max(best, counts[key])
    found: list[T] = []
    for key in counts:
        if counts[key] == best:
            found.append(key)
    return found


def quantiles(data: Collection[float], *, n: int = 4, method: str = "exclusive") -> list[float]:
    if n < 1:
        raise StatisticsError("n must be at least 1")
    ordered = sorted(data)
    size = len(ordered)
    if PYTHON >= 313 and size == 1:
        return ordered * (n - 1)
    if size < 2:
        raise StatisticsError(f"must have at least {'one data point' if PYTHON >= 313 else 'two data points'}")
    result: list[float] = []
    if method == "inclusive":
        for i in range(1, n):
            j, delta = divmod(i * (size - 1), n)
            result.append((ordered[j] * (n - delta) + ordered[j + 1] * delta) / n)
        return result
    if method == "exclusive":
        for i in range(1, n):
            j = i * (size + 1) // n
            j = 1 if j < 1 else min(j, size - 1)
            delta = i * (size + 1) - j * n
            result.append((ordered[j - 1] * (n - delta) + ordered[j] * delta) / n)
        return result
    raise ValueError(f"Unknown method: {method!r}")


def exponent_of(data: Collection[float]) -> int:
    largest = 0.0
    for x in data:
        largest = max(largest, abs(x)) if math.isfinite(x) else largest
    _, exponent = math.frexp(largest)
    return exponent


def mean_square(data: Collection[float], exponent: int, count: int) -> float:
    unbounded = exact_sum([x for x in data if not math.isfinite(x)])
    if unbounded != 0.0:
        return unbounded
    first = math.ldexp(data[0], -exponent)
    scaled = [math.ldexp(x, -exponent) - first for x in data]
    center = exact_sum(scaled) / len(scaled)
    return exact_sum([(x - center) ** 2 for x in scaled]) / count


def root_mean_square(data: Collection[float], count: int) -> float:
    exponent = exponent_of(data)
    square = mean_square(data, exponent, count)
    if math.isfinite(square):
        return math.ldexp(math.sqrt(square), exponent)
    if PYTHON >= 313:
        raise ValueError("inf or nan encountered in data")
    raise AttributeError("'float' object has no attribute 'numerator'")


def pvariance(data: Collection[float]) -> float:
    if len(data) < 1:
        raise StatisticsError("pvariance requires at least one data point")
    exponent = exponent_of(data)
    return math.ldexp(mean_square(data, exponent, len(data)), 2 * exponent)


def variance(data: Collection[float]) -> float:
    if len(data) < 2:
        raise StatisticsError("variance requires at least two data points")
    exponent = exponent_of(data)
    return math.ldexp(mean_square(data, exponent, len(data) - 1), 2 * exponent)


def pstdev(data: Collection[float]) -> float:
    if len(data) < 1:
        raise StatisticsError("pstdev requires at least one data point")
    return root_mean_square(data, len(data))


def stdev(data: Collection[float]) -> float:
    if len(data) < 2:
        raise StatisticsError("stdev requires at least two data points")
    return root_mean_square(data, len(data) - 1)


__all__ = [
    "StatisticsError",
    "fmean",
    "mean",
    "median",
    "median_high",
    "median_low",
    "mode",
    "multimode",
    "pstdev",
    "pvariance",
    "quantiles",
    "stdev",
    "variance",
]

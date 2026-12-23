from __future__ import annotations

import math
from collections.abc import Sequence
from typing import Final, TypeVar

T = TypeVar("T")
PYTHON: Final = 311


class StatisticsError(ValueError):
    pass


def exact_sum(data: Sequence[float]) -> float:
    return math.fsum(data)


def fmean(data: Sequence[float]) -> float:
    if len(data) == 0:
        raise StatisticsError("fmean requires at least one data point")
    return exact_sum(data) / len(data)


def mean(data: Sequence[float]) -> float:
    if len(data) == 0:
        raise StatisticsError("mean requires at least one data point")
    return exact_sum(data) / len(data)


def median(data: Sequence[float]) -> float:
    if len(data) == 0:
        raise StatisticsError("no median for empty data")
    ordered = sorted(data)
    n = len(ordered)
    if n % 2 == 1:
        return ordered[n // 2]
    return (ordered[n // 2 - 1] + ordered[n // 2]) / 2


def median_low(data: Sequence[float]) -> float:
    if len(data) == 0:
        raise StatisticsError("no median for empty data")
    ordered = sorted(data)
    n = len(ordered)
    return ordered[n // 2] if n % 2 == 1 else ordered[n // 2 - 1]


def median_high(data: Sequence[float]) -> float:
    if len(data) == 0:
        raise StatisticsError("no median for empty data")
    return sorted(data)[len(data) // 2]


def mode(data: Sequence[T]) -> T:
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


def multimode(data: Sequence[T]) -> list[T]:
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


def quantiles(data: Sequence[float], *, n: int = 4, method: str = "exclusive") -> list[float]:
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


def squared_deviations(data: Sequence[float]) -> float:
    center = exact_sum(data) / len(data)
    return exact_sum([(x - center) ** 2 for x in data])


def pvariance(data: Sequence[float]) -> float:
    if len(data) < 1:
        raise StatisticsError("pvariance requires at least one data point")
    return squared_deviations(data) / len(data)


def variance(data: Sequence[float]) -> float:
    if len(data) < 2:
        raise StatisticsError("variance requires at least two data points")
    return squared_deviations(data) / (len(data) - 1)


def pstdev(data: Sequence[float]) -> float:
    if len(data) < 1:
        raise StatisticsError("pstdev requires at least one data point")
    return math.sqrt(pvariance(data))


def stdev(data: Sequence[float]) -> float:
    if len(data) < 2:
        raise StatisticsError("stdev requires at least two data points")
    return math.sqrt(variance(data))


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

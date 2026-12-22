from __future__ import annotations

import math
from collections.abc import Sequence
from typing import TypeVar

T = TypeVar("T")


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
    "pstdev",
    "pvariance",
    "stdev",
    "variance",
]

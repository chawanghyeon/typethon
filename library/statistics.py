import math
from collections.abc import Iterable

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


class StatisticsError(ValueError):
    pass


def held[T](data: Iterable[T], least: int, text: str) -> list[T]:
    items = list(data)
    if len(items) < least:
        raise StatisticsError(text)
    return items


def fmean[T](data: Iterable[T]) -> float:
    items = held(data, 1, "fmean requires at least one data point")
    return math.fsum(items) / len(items)


def mean[T](data: Iterable[T]) -> T | float:
    items = held(data, 1, "mean requires at least one data point")
    if isinstance(items[0], int):
        return shared(sum(items), len(items))
    return float_mean(items)


def shared(total: int, count: int) -> int | float:
    return total // count if total % count == 0 else total / count


def product(one: float, other: float) -> tuple[float, float]:
    wide, far = one * 134217729.0, other * 134217729.0
    top, high = wide - (wide - one), far - (far - other)
    low, rest = one - top, other - high
    whole = one * other
    return whole, ((top * high - whole) + top * rest + low * high) + low * rest


def divided(parts: list[float], count: int) -> tuple[float, float]:
    by = float(count)
    found = math.fsum(parts) / by
    whole, rest = product(found, by)
    return found, math.fsum([*parts, -whole, -rest]) / by


def endless_sum[T](items: list[T]) -> float:
    total = 0.0
    for item in items:
        if not math.isfinite(item):
            total += item
    return total


def scale_of[T](items: list[T]) -> int:
    return math.frexp(max([abs(float(item)) for item in items if math.isfinite(item)], default=0.0))[1]


def float_mean[T](items: list[T]) -> float:
    endless = endless_sum(items)
    if endless != 0.0:
        return endless
    bits = scale_of(items)
    least = math.ldexp(1.0, bits - 900)
    found, rest = divided([math.ldexp(item, -bits) for item in items if abs(item) >= least], len(items))
    small, left = divided([float(item) for item in items if abs(item) < least], len(items))
    return math.ldexp(found + rest, bits) + (small + left)


def median[T](data: Iterable[T]) -> T | float:
    items = sorted(held(data, 1, "no median for empty data"))
    half = len(items) // 2
    return items[half] if len(items) % 2 == 1 else (items[half - 1] + items[half]) / 2


def median_low[T](data: Iterable[T]) -> T:
    items = sorted(held(data, 1, "no median for empty data"))
    return items[(len(items) - 1) // 2]


def median_high[T](data: Iterable[T]) -> T:
    items = sorted(held(data, 1, "no median for empty data"))
    return items[len(items) // 2]


def mode[T](data: Iterable[T]) -> T:
    return multimode(held(data, 1, "no mode for empty data"))[0]


def multimode[T](data: Iterable[T]) -> list[T]:
    counts: dict[T, int] = {}
    for item in data:
        counts[item] = counts.get(item, 0) + 1
    most = max(counts.values(), default=0)
    return [item for item, count in counts.items() if count == most]


def quantiles[T](data: Iterable[T], *, n: int = 4, method: str = "exclusive") -> list[T | float]:
    if n < 1:
        raise StatisticsError("n must be at least 1")
    items = sorted(held(data, 1, "must have at least one data point"))
    size = len(items)
    if size == 1:
        return [items[0] for _ in range(n - 1)]
    if method not in ("inclusive", "exclusive"):
        raise ValueError(f"Unknown method: {method!r}")
    found: list[T | float] = []
    for step in range(1, n):
        if method == "inclusive":
            at, more = divmod(step * (size - 1), n)
        else:
            at = min(max(step * (size + 1) // n, 1), size - 1) - 1
            more = step * (size + 1) - (at + 1) * n
        found.append((items[at] * (n - more) + items[at + 1] * more) / n)
    return found


def spread_of[T](items: list[T], bits: int, count: int) -> tuple[float, float]:
    scaled = [math.ldexp(item, -bits) for item in items]
    center = math.fsum(scaled) / len(scaled)
    parts: list[float] = []
    left: list[float] = []
    for item in scaled:
        gap = item - center
        back = gap - item
        rest = (item - (gap - back)) + (-center - back)
        whole, more = product(gap, gap)
        parts.extend([whole, more, 2.0 * gap * rest])
        left.extend([gap, rest])
    over = math.fsum(left)
    parts.append(-over * over / len(items))
    return divided(parts, count)


def int_variance(items: list[int], count: int) -> int | float:
    total = sum(items)
    return shared(len(items) * sum([item * item for item in items]) - total * total, len(items) * count)


def variance_of[T](items: list[T], count: int) -> T | float:
    if isinstance(items[0], int):
        return int_variance([int(item) for item in items], count)
    endless = endless_sum(items)
    if endless != 0.0:
        return endless
    bits = scale_of(items)
    square, rest = spread_of(items, bits, count)
    return math.ldexp(square + rest, 2 * bits)


def deviation_of[T](items: list[T], count: int) -> float:
    if endless_sum(items) != 0.0:
        raise ValueError("inf or nan encountered in data")
    bits = scale_of(items)
    square, rest = spread_of(items, bits, count)
    root = math.sqrt(square)
    if root == 0.0:
        return 0.0
    whole, more = product(root, root)
    return math.ldexp(root + ((square - whole) - more + rest) / (2.0 * root), bits)


def pvariance[T](data: Iterable[T]) -> T | float:
    items = held(data, 1, "pvariance requires at least one data point")
    return variance_of(items, len(items))


def variance[T](data: Iterable[T]) -> T | float:
    items = held(data, 2, "variance requires at least two data points")
    return variance_of(items, len(items) - 1)


def pstdev[T](data: Iterable[T]) -> float:
    items = held(data, 1, "pstdev requires at least one data point")
    return deviation_of(items, len(items))


def stdev[T](data: Iterable[T]) -> float:
    items = held(data, 2, "stdev requires at least two data points")
    return deviation_of(items, len(items) - 1)

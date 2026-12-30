from collections.abc import Callable, Mapping
from datetime import date, timedelta

from typethon.middle.types import Bound

ORDERS = (
    ("le", "TT_LE", "less_than_equal", "less than or equal to"),
    ("lt", "TT_LT", "less_than", "less than"),
    ("ge", "TT_GE", "greater_than_equal", "greater than or equal to"),
    ("gt", "TT_GT", "greater_than", "greater than"),
)
SPANS: dict[str, tuple[type, ...]] = {"date": (date,), "timedelta": (timedelta,)}
KEYS = tuple(key for key, *_ in ORDERS)


def counted(n: int, unit: str) -> str:
    return f"{n} {unit}{'' if n == 1 else 's'}"


def span_text(d: timedelta) -> str:
    minutes, seconds = divmod(d.seconds, 60)
    parts = (d.days, minutes // 60, minutes % 60, seconds, d.microseconds)
    units = zip(parts, ("day", "hour", "minute", "second", "microsecond"), strict=True)
    return " and ".join(counted(n, unit) for n, unit in units if n) or "0 seconds"


def bound_text(value: date | timedelta) -> str:
    return span_text(value) if isinstance(value, timedelta) else value.isoformat()


def bound_parts(value: date | timedelta) -> tuple[int, int, int]:
    if isinstance(value, timedelta):
        return value.days, value.seconds, value.microseconds
    return value.year, value.month, value.day


def bound_check(name: str) -> Callable[[Mapping[str, Bound | None]], str]:
    def check(limits: Mapping[str, Bound | None]) -> str:
        steps = []
        for key, op, kind, words in ORDERS:
            value = limits[key]
            if isinstance(value, date | timedelta):
                held = f"(tt_N_{name}){{{', '.join(map(str, bound_parts(value)))}}}"
                told = f'(tt_dt_limit){{"{kind}", "{words}", "{key}", "{bound_text(value)}"}}'
                holds = f"tt_order(tt_dt_cmp_{name}(v, &{held}, 0), {op})"
                steps.append(f"if (!{holds}) return tt_dt_past_{name}(v, node, e, loc, {told});")
        return f"{' '.join(steps)} return true;"

    return check

from collections.abc import Iterable


def joined(xs: Iterable[str]) -> str:
    return "-".join(xs)

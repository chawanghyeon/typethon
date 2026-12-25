from enum import Enum


class Kind(Enum):
    WIDE = "w"


def describe(kind: Kind) -> str:
    return f"{kind!r} {kind}"

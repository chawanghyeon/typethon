from typing import Self

__all__ = ["Enum", "IntEnum", "StrEnum", "auto", "unique"]
__lacks__ = {"IntFlag": "an `IntFlag` also acts as an int in `|`, comparisons and `str`; use `Flag`"}


@members
class Enum:
    number_of_member: int

    def __repr__(self) -> str:
        return f"<{type(self).__name__}.{self.name}: {self.value!r}>"

    def __str__(self) -> str:
        return f"{type(self).__name__}.{self.name}"

    def __format__(self, spec: str) -> str:
        return format(str(self), spec)

    def __hash__(self) -> int:
        return hash_int(self.number_of_member)

    def __eq__(self, other: Self) -> bool:
        return self.number_of_member == other.number_of_member


class IntEnum(int, Enum):
    def __format__(self, spec: str) -> str:
        return format(self.value, spec)

    def __str__(self) -> str:
        return str(self.value)

    def __lt__(self, other: Self) -> bool:
        return self.value < other.value


class StrEnum(str, Enum):
    def __format__(self, spec: str) -> str:
        return format(self.value, spec)

    def __str__(self) -> str:
        return self.value

    def __lt__(self, other: Self) -> bool:
        return self.value < other.value


def auto() -> int:
    return 0


def unique() -> int:
    return 0

from collections.abc import Iterator
from typing import Self

__all__ = ["Enum", "Flag", "IntEnum", "StrEnum", "auto", "unique"]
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


def is_single(value: int) -> bool:
    return value > 0 and value & (value - 1) == 0


def flag_bits(value: int, width: int) -> str:
    digits = bin(value if value >= 0 else (1 << value.bit_length()) + value)[2:]
    sign = "0" if value >= 0 else "1"
    if value < 0:
        digits = digits.rjust(value.bit_length(), "0")
    return f"0b{sign} {digits.rjust(width, sign)}"


@members
@bits
class Flag:
    number_of_member: int

    @inner
    def allowed(self) -> int:
        mask = 0
        for _, value in raw_members(self):
            mask |= value
        return mask

    @inner
    def singles(self) -> list[Self]:
        return [raw_member(self, value) for _, value in raw_members(self) if is_single(value)]

    @inner
    def made(self, value: int) -> Self:
        mask = self.allowed()
        size = mask.bit_length()
        whole = (1 << size) - 1
        if value < ~whole or value > whole or value & (whole ^ mask) != 0:
            width = max(value.bit_length(), size)
            text = f"<flag {raw_name(self)!r}> invalid value {value}"
            raise ValueError(f"{text}\n    given {flag_bits(value, width)}\n  allowed {flag_bits(mask, width)}")
        return raw_member(self, value + whole + 1 if value < 0 else value)

    @property
    def value(self) -> int:
        return self.number_of_member

    @property
    def name(self) -> str | None:
        for name, value in raw_members(self):
            if value == self.number_of_member:
                return name
        if self.number_of_member == 0:
            return None
        named = raw_members(self)
        return "|".join([name for name, value in named if is_single(value) and value & self.number_of_member != 0])

    def __or__(self, other: Self) -> Self:
        return raw_member(self, self.number_of_member | other.number_of_member)

    def __and__(self, other: Self) -> Self:
        return raw_member(self, self.number_of_member & other.number_of_member)

    def __xor__(self, other: Self) -> Self:
        return raw_member(self, self.number_of_member ^ other.number_of_member)

    def __invert__(self) -> Self:
        return raw_member(self, self.allowed() & ~self.number_of_member)

    def __contains__(self, other: Self) -> bool:
        return other.number_of_member & self.number_of_member == other.number_of_member

    def __bool__(self) -> bool:
        return self.number_of_member != 0

    def __iter__(self) -> Iterator[Self]:
        for one in self.singles():
            if one.number_of_member & self.number_of_member != 0:
                yield one

    def __eq__(self, other: Self) -> bool:
        return self.number_of_member == other.number_of_member

    def __hash__(self) -> int:
        return hash_int(self.number_of_member)

    def __str__(self) -> str:
        name = self.name
        return f"{raw_name(self)}({self.number_of_member})" if name is None else f"{raw_name(self)}.{name}"

    def __repr__(self) -> str:
        name = self.name
        value = self.number_of_member
        return f"<{raw_name(self)}: {value}>" if name is None else f"<{raw_name(self)}.{name}: {value}>"

    def __format__(self, spec: str) -> str:
        return format(str(self), spec)


def auto() -> int:
    return 0


def unique() -> int:
    return 0

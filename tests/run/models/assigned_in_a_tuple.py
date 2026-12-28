from typing import Self

from pydantic import BaseModel, ConfigDict, ValidationError, field_validator

from typethon import inout


class Gauge(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    level: int
    top: int = 9

    @field_validator("level")
    @classmethod
    def fits(cls, value: int) -> int:
        if value < 0:
            raise ValueError("negative")
        return value


class Tank(Gauge):
    @field_validator("level")
    @classmethod
    def fits(cls, value: int) -> int:
        if value < 10:
            raise ValueError("a tank holds ten")
        return value * 2


class Label:
    def __init__(self, text: str) -> None:
        self.text: str = text
        self.level: int = 0

    @property
    def title(self) -> str:
        return self.text

    @title.setter
    def title(self: inout[Self], value: str) -> None:
        self.text = value.strip()


def halves(n: int) -> tuple[int, int]:
    return n // 2, n - n // 2


def put(gauge: inout[Gauge], value: int) -> None:
    try:
        gauge.top, gauge.level = value, value
    except ValidationError as error:
        print(error)
    print(repr(gauge))


def main() -> None:
    gauges: list[Gauge] = [Gauge(level=1), Tank(level=10)]
    for i in range(len(gauges)):
        put(gauges[i], 5)
        put(gauges[i], -5)
        put(gauges[i], 30)
    gauge = Gauge(level=3, top=4)
    gauge.level, gauge.top = gauge.top, gauge.level
    print(repr(gauge))
    try:
        rest, gauge.level = 7, gauge.level - 10
        print(rest)
    except ValidationError as error:
        print(error.error_count(), repr(gauge))
    (low, gauge.level), gauge.top = halves(9), 1
    print(low, repr(gauge))
    gauge.level, low = halves(20)
    print(low, repr(gauge))
    label = Label("a")
    label.title, label.level = " b ", 2
    print(label.title, label.level)


if __name__ == "__main__":
    main()

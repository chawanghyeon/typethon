from decimal import Decimal
from typing import Any

from pydantic import BaseModel, Field, SecretStr


class Inner(BaseModel):
    shown: int = 1
    hidden: int = Field(default=2, exclude=True)


class Limits(BaseModel):
    table: dict[str, int] = {"a": 1, "b": 2}
    ids: set[int] = {0, 8}
    price: Decimal = Decimal("1.0")
    shift: float = 0.0
    name: str = "n"
    note: str | None = None
    data: Any = None
    key: SecretStr = SecretStr("one")
    inner: Inner = Inner(shown=1, hidden=2)


def shown(item: Limits) -> str:
    return item.model_dump_json(exclude_defaults=True)


def main() -> None:
    print(shown(Limits()))
    print(shown(Limits(table={"b": 2, "a": 1})))
    print(shown(Limits(table={"b": 2, "a": 2})))
    print(shown(Limits(ids={8, 0})))
    print(shown(Limits(price=Decimal("1.00"))))
    print(shown(Limits(shift=-0.0)))
    print(shown(Limits(price=Decimal("1.01"), shift=0.5)))
    print(shown(Limits(note="x", data={"k": 1})))
    print(shown(Limits(key=SecretStr("two"))))
    print(shown(Limits(key=SecretStr("one"))))
    print(shown(Limits(inner=Inner(shown=1, hidden=3))))


if __name__ == "__main__":
    main()

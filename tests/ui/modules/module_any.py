from typing import Any

from pydantic import BaseModel, field_validator


class Item(BaseModel):
    count: int

    @field_validator("count", mode="before")
    @classmethod
    def whole(cls, value: Any) -> Any:
        if isinstance(value, bool):
            raise ValueError("must be a whole number")
        return value


def total(items: list[Item]) -> int:
    return sum(item.count for item in items)

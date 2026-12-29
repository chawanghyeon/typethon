from dataclasses import dataclass
from typing import Annotated, Generic, NamedTuple, TypeVar

from pydantic import BaseModel, Field, TypeAdapter

Count = Annotated[int, Field(gt=0)]
T = TypeVar("T")

COUNTS = TypeAdapter(list[Count])


@dataclass
class Row:
    count: Count


class Pair(NamedTuple):
    left: int
    right: Annotated[int, Field(lt=9)]


class Order(BaseModel):
    row: Row
    pair: Pair


class Page(BaseModel, Generic[T]):
    first: T


class Counts(Page[Count]):
    size: int = 0


def main() -> None:
    print(Order.model_validate_json('{"row": {"count": 0}, "pair": [1, 9]}'))
    print(Page[Count].model_validate_json('{"first": 0}'), Counts.model_validate_json('{"first": 0}'))


if __name__ == "__main__":
    main()

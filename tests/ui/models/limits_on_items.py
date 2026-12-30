from decimal import Decimal
from typing import Annotated

from pydantic import AfterValidator, AwareDatetime, BaseModel, Field, PositiveInt, StringConstraints


class Prices(BaseModel):
    prices: list[Annotated[Decimal, Field(gt=0)]]


class Times(BaseModel):
    times: list[AwareDatetime]


class Names(BaseModel):
    names: list[Annotated[str, StringConstraints(strip_whitespace=True, min_length=1)]]


class Rows(BaseModel):
    rows: list[Annotated[list[int], Field(max_length=2)]]


class Cells(BaseModel):
    cells: dict[tuple[int, int], PositiveInt]


class Marks(BaseModel):
    marks: list[PositiveInt | str]


class Either(BaseModel):
    either: Annotated[int, Field(gt=0)] | str


class Maybe(BaseModel):
    maybe: Annotated[str, AfterValidator(str.lower)] | None = None


def main() -> None:
    print(Prices(prices=[]), Times(times=[]), Names(names=[]), Rows(rows=[]), Cells(cells={}), Marks(marks=[]))
    print(Either(either="a"), Maybe())


if __name__ == "__main__":
    main()

from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field

Count = Annotated[int, Field(gt=0)]


class Order(BaseModel):
    counts: list[Count]


class Named(BaseModel):
    names: dict[str, Annotated[str, Field(min_length=2)]]


class Either(BaseModel):
    either: Annotated[int, Field(gt=0)] | str


class Maybe(BaseModel):
    maybe: Annotated[str, AfterValidator(str.lower)] | None = None


def main() -> None:
    print(Order(counts=[1]), Named(names={}), Either(either="a"), Maybe())


if __name__ == "__main__":
    main()

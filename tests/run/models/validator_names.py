from typing import Self

from pydantic import BaseModel, ConfigDict, ValidationError, model_validator

limit = 10


class Quota(BaseModel):
    limit: int
    size: int

    @model_validator(mode="after")
    def below(self) -> Self:
        if self.limit > limit:
            raise ValueError(f"{self.limit} is above {limit}")
        return self


class Order(BaseModel):
    model_config = ConfigDict(frozen=True)

    names: list[str]
    name: str
    amounts: list[int]

    @model_validator(mode="after")
    def names_known(self) -> Self:
        """The name is one of the names."""
        found = [n for n in self.names if n == self.name]
        if not found:
            raise ValueError("unknown name")
        return self

    @model_validator(mode="after")
    def amounts_match(self) -> Self:
        found = len(self.amounts)
        if found == 0:
            return self
        for name in self.names:
            if len(name) > found:
                raise ValueError(f"{name} is longer than {found}")
        return self


class Counted(Order):
    @model_validator(mode="after")
    def few(self) -> Self:
        assert len(self.names) < 3, "too many names"
        return self


def order(names: list[str], amounts: list[int]) -> str:
    try:
        return repr(Counted(names=[*names], name="a", amounts=[*amounts]))
    except ValidationError as error:
        return str(error)


def main() -> None:
    print(repr(Quota(limit=5, size=1)))
    for text in ('{"limit": 11, "size": 1}', '{"limit": 2, "size": 3}'):
        try:
            print(repr(Quota.model_validate_json(text)))
        except ValidationError as error:
            print(error)
    try:
        print(repr(Quota(limit=50, size=1)))
    except ValidationError as error:
        print(error)
    print(repr(Quota.model_construct(limit=99, size=0)))
    print(order(["a", "bb"], [1, 2]))
    print(order(["x"], [1, 2]))
    print(order(["a", "long"], [1, 2]))
    print(order(["a", "long"], []))
    print(order(["a", "b", "c"], []))
    print(repr(Order.model_construct(names=["z"], name="q", amounts=[1])))


if __name__ == "__main__":
    main()

from pydantic import BaseModel
from pydantic.dataclasses import dataclass


class Money(BaseModel):
    amount: int
    unit: str = "won"

    def __str__(self) -> str:
        return f"{self.amount} {self.unit}"


class Price(Money):
    taxed: bool = False


class Key(BaseModel):
    text: str

    def __repr__(self) -> str:
        return f"Key<{len(self.text)}>"


class LongKey(Key):
    size: int = 0


class Named(LongKey):
    name: str = "n"

    def __repr__(self) -> str:
        return self.name + " " + super().__repr__()


@dataclass
class Point:
    x: int

    def __repr__(self) -> str:
        return f"<{self.x}>"


@dataclass
class Deep(Point):
    z: int = 0


class Wallet(BaseModel):
    money: list[Money]
    key: Key


def main() -> None:
    print(Money(amount=3), repr(Money(amount=3)))
    print(Price(amount=3), repr(Price(amount=3)))
    print(Key(text="abc"), repr(Key(text="abc")))
    print(LongKey(text="abc"), repr(LongKey(text="abc")))
    print(Named(text="abc"), repr(Named(text="abc")))
    print(Point(x=1), repr(Point(x=1)))
    print(Deep(x=1), repr(Deep(x=1)))
    print(Wallet(money=[Money(amount=1)], key=Key(text="z")))


if __name__ == "__main__":
    main()

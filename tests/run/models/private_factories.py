from pydantic import BaseModel, Field, PrivateAttr, ValidationError, field_validator, model_validator

COUNT: list[int] = [0]
step = 10


def number() -> int:
    global COUNT
    COUNT[0] += 1
    return COUNT[0]


def stepped(size: int) -> str:
    return "by " + str(size)


class Ticket(BaseModel):
    price: int = Field(gt=0)
    _number: int = PrivateAttr(default_factory=number)

    def shown(self) -> str:
        return f"{self._number}:{self.price}"


class Seat(BaseModel):
    step: int
    row: str = "a"
    _number: int = PrivateAttr(default_factory=number)
    _label: str = PrivateAttr(default_factory=lambda: stepped(step))

    @field_validator("row")
    @classmethod
    def upper(cls, value: str) -> str:
        if value == "":
            raise ValueError("no row")
        return value.upper()

    @model_validator(mode="after")
    def numbered(self) -> "Seat":
        if self.step < self._number:
            raise ValueError(f"{self.step} is below {self._number}")
        return self

    def shown(self) -> str:
        return f"{self._number}:{self.step}{self.row} {self._label}"


def ticket(price: int) -> str:
    try:
        return Ticket(price=price).shown()
    except ValidationError as error:
        return f"{error.error_count()} error"


def seat(size: int, row: str) -> str:
    try:
        return Seat(step=size, row=row).shown()
    except ValidationError as error:
        return str(error)


def main() -> None:
    print(ticket(5), ticket(-1), ticket(-2), ticket(6))
    try:
        Ticket.model_validate_json('{"price": 0}')
    except ValidationError:
        print("bad json")
    print(ticket(7), COUNT)
    print(seat(50, "b"))
    print(seat(50, ""))
    print(seat(2, "c"))
    print(Seat.model_validate_json('{"step": 60}').shown())
    print(Seat.model_construct(step=1, row="").shown(), COUNT)


if __name__ == "__main__":
    main()

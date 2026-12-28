from pydantic import RootModel, ValidationError, field_validator, model_validator


class Pair(RootModel[list[int]]):
    @model_validator(mode="after")
    def two(self) -> "Pair":
        if len(self.root) != 2:
            raise ValueError("needs two numbers")
        return self


class Code(RootModel[str]):
    @field_validator("root")
    @classmethod
    def upper(cls, value: str) -> str:
        return value.upper()

    @model_validator(mode="after")
    def short(self) -> "Code":
        assert len(self.root) < 4, "too long"
        return self


class Size(RootModel[int]):
    root: int = 0

    @model_validator(mode="after")
    def positive(self) -> "Size":
        if self.root <= 0:
            raise ValueError("no size")
        return self


def pair(numbers: list[int]) -> str:
    try:
        return repr(Pair([*numbers]))
    except ValidationError as error:
        return str(error)


def code(text: str) -> str:
    try:
        return repr(Code(text))
    except ValidationError as error:
        return str(error)


def main() -> None:
    print(pair([1, 2]))
    print(pair([1, 2, 3]))
    print(code("ab"))
    print(code("abcd"))
    try:
        Pair.model_validate_json("[1]")
    except ValidationError as error:
        print(error)
    try:
        print(repr(Size(3)), repr(Size(-1)))
    except ValidationError as error:
        print(error)
    try:
        print(repr(Size()))
    except ValidationError as error:
        print(error)


if __name__ == "__main__":
    main()

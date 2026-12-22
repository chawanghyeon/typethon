from typing import Any

from pydantic import BaseModel, RootModel, field_serializer, model_serializer


class Wrapped(BaseModel):
    a: int

    @field_serializer("a", mode="wrap")
    def wrapped(self, value: int, handler: Any) -> int:
        return value


class Informed(BaseModel):
    a: int

    @field_serializer("a")
    def informed(self, value: int, info: Any) -> int:
        return value


class Untyped(BaseModel):
    a: int

    @field_serializer("a")
    def untyped(self, value: int):
        return value


class Unknown(BaseModel):
    a: int

    @field_serializer("zzz")
    def unknown(self, value: int) -> int:
        return value


class Timing(BaseModel):
    a: int | None

    @field_serializer("a", when_used="unless-none")
    def timing(self, value: int | None) -> int | None:
        return value


class Twice(BaseModel):
    a: int

    @model_serializer
    def first(self) -> dict[str, int]:
        return {"a": self.a}

    @model_serializer
    def second(self) -> dict[str, int]:
        return {"b": self.a}


class Rooted(RootModel[list[int]]):
    @model_serializer
    def listed(self) -> list[int]:
        return self.root


def main() -> None:
    print(Wrapped(a=1), Informed(a=1), Untyped(a=1), Unknown(a=1), Timing(a=None), Twice(a=1), Rooted([1]))


if __name__ == "__main__":
    main()

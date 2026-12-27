from typing import Annotated

from pydantic import AfterValidator, BaseModel, computed_field, field_validator, model_validator


def add_a(value: str) -> str:
    return value + "a"


def add_b(value: str) -> str:
    return value + "b"


class Base(BaseModel):
    text: str
    code: Annotated[str, AfterValidator(add_a)] = "-"
    plain: Annotated[str, AfterValidator(add_a)] = "-"

    @field_validator("text")
    @classmethod
    def first(cls, value: str) -> str:
        return value + ".first"

    @field_validator("text")
    @classmethod
    def second(cls, value: str) -> str:
        return value + ".second"

    @field_validator("code")
    @classmethod
    def ended(cls, value: str) -> str:
        return value + "."

    @model_validator(mode="after")
    def one(self) -> "Base":
        print("one", self.text)
        return self

    @model_validator(mode="after")
    def two(self) -> "Base":
        print("two", self.text)
        return self

    @computed_field
    @property
    def size(self) -> int:
        return len(self.text)

    @computed_field
    @property
    def double(self) -> int:
        return len(self.text) * 2


class Child(Base):
    code: Annotated[str, AfterValidator(add_b)] = "-"
    plain: str = "-"

    @field_validator("text")
    @classmethod
    def first(cls, value: str) -> str:
        return value + ".child"

    @model_validator(mode="after")
    def one(self) -> "Child":
        print("child", self.text)
        return self

    @computed_field
    @property
    def size(self) -> int:
        return -len(self.text)


class Grandchild(Child):
    @field_validator("text")
    @classmethod
    def third(cls, value: str) -> str:
        return value + ".third"


def main() -> None:
    print(repr(Base(text="a", code="x", plain="y")))
    print(repr(Child(text="a", code="x", plain="y")))
    print(Child.model_validate_json('{"text": "b", "code": "x", "plain": "y"}').model_dump_json())
    print(Child(text="c", code="x", plain="y").model_dump())
    print(repr(Grandchild(text="d", code="x", plain="y")))


if __name__ == "__main__":
    main()

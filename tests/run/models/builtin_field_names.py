from dataclasses import dataclass, field

from pydantic import BaseModel, Field, ValidationError, field_validator


class Usage(BaseModel):
    files: int
    bytes: int
    type: str = "disk"
    id: int = 0
    input: list[int] = []
    float: str = "f"


class Shape(BaseModel):
    list: str = Field(min_length=2)
    tuple: dict[str, int]
    set: str = "s"

    @field_validator("list")
    @classmethod
    def lower(cls, value: str) -> str:
        return value.lower()


class Checked(BaseModel):
    len: str = Field(min_length=2)
    repr: int = Field(ge=1)
    str: int


@dataclass(kw_only=True)
class Part:
    bytes: int
    tuple: str = "t"
    marks: list[str] = field(default_factory=list)


def main() -> None:
    usage = Usage(files=1, bytes=20)
    print(usage, usage.bytes + 1, usage.type, usage.id, usage.input, usage.float)
    print(Usage.model_validate_json('{"files": 2, "bytes": "3", "input": ["4"], "float": "g"}'))
    print(usage.model_dump_json(), usage.model_dump())
    shape = Shape(list="ABC", tuple={"a": 1})
    print(shape, shape.list, shape.tuple["a"], shape.model_dump_json())
    try:
        Shape(list="a", tuple={})
    except ValidationError as error:
        print(error)
    part = Part(bytes=3, marks=["m"])
    print(part, part.bytes, part.tuple)
    print(Checked(len="abc", repr=2, str=5), Checked.model_validate_json('{"len": "ab", "repr": 1, "str": 1}'))
    try:
        Checked(len="a", repr=0, str=1)
    except ValidationError as error:
        print(error)


if __name__ == "__main__":
    main()

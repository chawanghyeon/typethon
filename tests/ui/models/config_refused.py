from enum import Enum

from pydantic import BaseModel, ConfigDict


class Color(Enum):
    RED = "red"


class Paint(BaseModel):
    model_config = ConfigDict(use_enum_values=True)

    color: Color


class Strict(BaseModel):
    model_config = ConfigDict(strict=True)

    count: int


class Short(BaseModel):
    model_config = ConfigDict(str_max_length=-1)

    name: str


def main() -> None:
    print(Paint(color=Color.RED), Strict(count=1), Short(name="a"))


if __name__ == "__main__":
    main()

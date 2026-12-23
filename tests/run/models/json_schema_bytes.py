from enum import Enum
from typing import Generic, TypeVar

from pydantic import BaseModel, ConfigDict

T = TypeVar("T")


class Color(Enum):
    """The paint."""

    RED = "red"
    BLUE = "blue"


class Blob(BaseModel):
    data: bytes = b"abc"
    color: Color = Color.RED


class Packed(BaseModel):
    model_config = ConfigDict(ser_json_bytes="base64", title="A packed blob")

    data: bytes = b"\xff\xfe"
    weight: float = 1


class Box(BaseModel, Generic[T]):
    """A box."""

    item: T


class Holder(BaseModel):
    box: Box[int | None]


def main() -> None:
    print(Blob.model_json_schema())
    print(Packed.model_json_schema())
    print(Packed.model_json_schema(mode="serialization"))
    print(Holder.model_json_schema())


if __name__ == "__main__":
    main()

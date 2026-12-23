from typing import Annotated

from pydantic import BaseModel, PlainSerializer


def spelled(value: int) -> str:
    text = ""
    for _ in range(value):
        text += "x"
    return text


class Item(BaseModel):
    size: Annotated[int, PlainSerializer(spelled, return_type=str)] = 2


def main() -> None:
    print(Item.model_json_schema(mode="serialization"))


if __name__ == "__main__":
    main()

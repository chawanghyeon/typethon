from typing import Annotated

from pydantic import AfterValidator, BaseModel, Field, ValidationError


def halve(value: int) -> int:
    return value // 2


class Order(BaseModel):
    size: Annotated[int, AfterValidator(halve), Field(le=10)]
    name: Annotated[str, AfterValidator(str.strip), Field(min_length=2)]


def main() -> None:
    try:
        Order(size=40, name=" a ")
    except ValidationError as e:
        print(e.errors())
    try:
        Order.model_validate_json('{"size": 40, "name": " a "}')
    except ValidationError as e:
        print(e.errors())


if __name__ == "__main__":
    main()

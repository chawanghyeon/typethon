from typing import Annotated

from pydantic import AfterValidator, BaseModel


class Order(BaseModel):
    name: Annotated[str, AfterValidator(str.removeprefix)]


def main() -> None:
    print(Order(name="a"))


if __name__ == "__main__":
    main()

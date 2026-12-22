from typing import Annotated

from pydantic import AfterValidator, BaseModel

Name = Annotated[str, AfterValidator(str.title)]


class Person(BaseModel):
    name: Name
    others: list[Name] = []


def greet(who: Name) -> str:
    return "hi " + who


def main() -> None:
    print(Person(name="a"), greet("b"))


if __name__ == "__main__":
    main()

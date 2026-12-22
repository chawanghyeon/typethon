from typing import Annotated

from pydantic import AfterValidator, BaseModel, BeforeValidator, PlainSerializer, ValidationError

Name = Annotated[str, BeforeValidator(str.strip), AfterValidator(str.title)]


def short(value: str) -> str:
    if len(value) > 6:
        raise ValueError("too long")
    return value


class Person(BaseModel):
    name: Name
    title: Annotated[str, AfterValidator(lambda value: value.upper())] = "DR"
    code: Annotated[str, AfterValidator(short), AfterValidator(str.lower)] = "ab"
    score: Annotated[float, PlainSerializer(lambda value: f"{value:.1f}", return_type=str)] = 1.0
    size: Annotated[int, AfterValidator(abs)] = 1


def main() -> None:
    person = Person(name="  ada lovelace ", title="prof", code="ABC", score=2.25, size=-4)
    print(repr(person))
    print(person.model_dump_json())
    print(repr(Person.model_validate_json('{"name": " grace hopper", "code": "XY"}')))
    try:
        Person(name="x", code="TOOLONGCODE")
    except ValidationError as error:
        print(error)


if __name__ == "__main__":
    main()

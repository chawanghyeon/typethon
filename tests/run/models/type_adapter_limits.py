from typing import Annotated, Any

from pydantic import Field, FiniteFloat, PositiveInt, TypeAdapter, ValidationError

Short = Annotated[str, Field(max_length=2)]
COUNT = TypeAdapter(PositiveInt)
WORDS = TypeAdapter(dict[Short, list[PositiveInt | None]])
PAIR = TypeAdapter(tuple[Annotated[str, Field(pattern="^a")], FiniteFloat])
ONE = TypeAdapter(Short)


def main() -> None:
    print(COUNT.validate_json("3") + 1, ONE.validate_json('"ab"').upper())
    for text in ("0", '"x"', "7"):
        try:
            print(COUNT.validate_json(text), COUNT.dump_json(COUNT.validate_json(text)))
        except ValidationError as e:
            print(e)
    for text in ('{"ab": [1, null]}', '{"abc": [0], "a": [null, -1]}'):
        try:
            print(WORDS.validate_json(text))
        except ValidationError as e:
            print(e)
    data: Any = ["b", 1.5]
    try:
        print(PAIR.validate_python(data))
    except ValidationError as e:
        print(e)
    try:
        print(ONE.validate_json('"abc"'))
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()

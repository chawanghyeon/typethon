from pydantic import AliasChoices, BaseModel, ConfigDict, Field, ValidationError


class User(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str = Field(validation_alias=AliasChoices("name", "full_name", "fname"))
    age: int = Field(default=1, ge=0, validation_alias=AliasChoices("age", "years"))
    nick: str = Field(default="n", alias="handle")


def read(text: str) -> str:
    try:
        return repr(User.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def main() -> None:
    print(read('{"fname": "x", "years": 3, "handle": "q"}'))
    print(read('{"full_name": "y", "name": "z", "nick": "w"}'))
    print(read('{"years": -1}'))
    print(read("{}"))
    print(read('{"fname": 1, "years": "x", "age": -1}'))
    print(read('{"name": 3}'))
    u = User(full_name="a", nick="k")  # type: ignore
    print(repr(u), u.model_dump_json(by_alias=True), u.model_dump_json())


if __name__ == "__main__":
    main()

from pydantic import BaseModel, ConfigDict, Field


class User(BaseModel):
    model_config = ConfigDict(validate_by_name=True)

    user_name: str = Field(alias="userName")
    token: str = Field(default="t0k", repr=False)
    tags: list[str] = Field(default_factory=list, repr=False)
    note: str = "n"


def main() -> None:
    a = User(userName="ann")
    b = User(user_name="bob", token="secret")
    print(repr(a))
    print(a)
    print(repr(b), b.token)
    print(a.model_dump_json(by_alias=True))
    print(b.model_dump_json())
    c = User.model_validate_json('{"user_name": "cy", "token": "x"}')
    d = User.model_validate_json('{"userName": "di"}')
    print(repr(c), repr(d))


if __name__ == "__main__":
    main()

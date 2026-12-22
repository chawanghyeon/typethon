from pydantic import BaseModel, ConfigDict, Field
from pydantic.alias_generators import to_camel


class User(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True, str_strip_whitespace=True)

    first_name: str
    login_count: int = 0
    nick: str = Field(default="none", alias="handle")


def main() -> None:
    a = User(firstName="  Ada ", loginCount=2)  # type: ignore
    b = User(first_name="Bob", handle="bb")
    print(repr(a))
    print(repr(b))


if __name__ == "__main__":
    main()

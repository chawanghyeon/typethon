from pydantic import AliasChoices, BaseModel, ConfigDict, Field, ValidationError, computed_field
from pydantic.alias_generators import to_camel, to_pascal


class Plain(BaseModel):
    first_name: str
    login_count: int = Field(default=0, ge=0)
    home_town: str = Field(default="-", alias="town")


class Camel(Plain):
    model_config = ConfigDict(alias_generator=to_camel, populate_by_name=True)

    last_name: str = "x"

    @computed_field
    @property
    def full_name(self) -> str:
        return f"{self.first_name} {self.last_name}"

    @computed_field(alias="count_text")
    @property
    def shown_count(self) -> str:
        return str(self.login_count)


class Pascal(Camel):
    model_config = ConfigDict(alias_generator=to_pascal)


class Parts(BaseModel):
    model_config = ConfigDict(alias_generator=to_camel)

    user_id: int = Field(validation_alias="UID")
    nick_name: str = Field(default="n", validation_alias=AliasChoices("nick", "handle"))
    home_town: str = Field(default="h", serialization_alias="TOWN")


class Unnamed(BaseModel):
    user_id: int = Field(validation_alias="UID")


def read(text: str) -> str:
    try:
        return repr(Camel.model_validate_json(text))
    except ValidationError as e:
        return str(e)


def main() -> None:
    made = Camel(first_name="ann", login_count=2, last_name="lee")
    print(made.model_dump_json(by_alias=True))
    print(made.model_dump_json())
    print(read('{"firstName": "bob", "loginCount": 3, "lastName": "ray", "town": "u"}'))
    print(read('{"firstName": "bob", "loginCount": -3}'))
    print(list(Camel.model_json_schema()["properties"]))
    print(Camel.model_json_schema(mode="serialization"))
    print(Pascal(first_name="cy").model_dump_json(by_alias=True))
    print(Plain(first_name="cy").model_dump_json(by_alias=True))
    parts = Parts.model_validate_json('{"UID": 3, "handle": "k", "homeTown": "t"}')
    print(parts.model_dump_json(by_alias=True), parts.model_dump_json())
    print(Parts.model_json_schema())
    print(Parts.model_json_schema(mode="serialization"))
    print(Unnamed(UID=1).model_dump_json(by_alias=True))  # type: ignore


if __name__ == "__main__":
    main()

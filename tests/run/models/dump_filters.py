from pydantic import BaseModel, Field, computed_field


class Address(BaseModel):
    city: str
    zip_code: str = Field(default="000", alias="zipCode")
    street: str = "main"


class User(BaseModel):
    id: int
    name: str
    secret: str = "s"
    address: Address
    tags: list[str] = []
    friends: list[Address] = []

    @computed_field
    @property
    def label(self) -> str:
        return self.name.upper()


def main() -> None:
    user = User(
        id=1,
        name="ann",
        address=Address(city="Seoul"),
        tags=["a", "b"],
        friends=[Address(city="Busan", street="x"), Address(city="Daegu")],
    )
    print(user.model_dump_json(include={"id", "name"}))
    print(user.model_dump_json(exclude={"secret", "tags", "friends"}))
    print(user.model_dump_json(exclude={"address": {"street"}, "friends": True}))
    print(user.model_dump_json(include={"address": {"city"}, "id": True}))
    print(user.model_dump_json(include={"label", "id"}))
    print(user.model_dump_json(exclude={"friends": {"__all__": {"street"}}}))
    print(user.model_dump_json(include={"friends": {"__all__": {"city"}}}, indent=2))
    print(user.model_dump_json(by_alias=True, include={"address"}))
    print(user.model_dump_json(round_trip=True, exclude={"address", "friends"}))
    print(user.model_dump_json(exclude_computed_fields=True, exclude={"friends", "address"}))
    print(user.model_dump(exclude={"address", "friends"}, mode="json"))
    print(user.model_dump(include={"id"}))
    print(user.model_dump_json(include={"id"}, exclude={"id"}))


if __name__ == "__main__":
    main()

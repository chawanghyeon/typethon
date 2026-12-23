from pydantic import AliasChoices, BaseModel, ConfigDict, EmailStr, Field, ValidationError, model_validator


class User(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    name: str = Field(alias="fullName", min_length=2)
    age: int = Field(default=1, ge=0, validation_alias=AliasChoices("years", "old"))
    mails: list[EmailStr] = Field(default=[], alias="emails")


class Pair(BaseModel):
    model_config = ConfigDict(populate_by_name=True)

    left: int = Field(alias="l")
    right: int = Field(validation_alias=AliasChoices("r", "second"))

    @model_validator(mode="after")
    def ordered(self) -> "Pair":
        if self.left > self.right:
            raise ValueError("left is above right")
        return self


class Plain(BaseModel):
    size: int = Field(validation_alias=AliasChoices("size", "length"), gt=0)


def main() -> None:
    try:
        User(fullName="a", years=-1, emails=["bad"])  # type: ignore
    except ValidationError as e:
        print(e)
    try:
        User(name="a", old=-1, mails=["ok@example.com", "bad"])  # type: ignore
    except ValidationError as e:
        print(e)
    try:
        User(name="a", age=-1)
    except ValidationError as e:
        print(e)
    print(repr(User(name="ann", old=3)))  # type: ignore
    try:
        Pair(l=2, r=1)  # type: ignore
    except ValidationError as e:
        print(e)
    try:
        Pair(left=2, second=1)  # type: ignore
    except ValidationError as e:
        print(e)
    try:
        Plain(length=0)  # type: ignore
    except ValidationError as e:
        print(e)
    print(repr(Plain(size=2)), repr(Plain(length=3)))  # type: ignore


if __name__ == "__main__":
    main()

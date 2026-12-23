from pydantic import BaseModel, ConfigDict, Field, ValidationError, field_validator


class Account(BaseModel):
    model_config = ConfigDict(validate_assignment=True, str_strip_whitespace=True)

    owner: str = Field(min_length=2)
    balance: int = Field(ge=0)
    tags: list[str] = []

    @field_validator("owner")
    @classmethod
    def title(cls, value: str) -> str:
        return value.title()


def main() -> None:
    account = Account(owner="ann", balance=5)
    print(account)
    account.balance = 7
    account.owner = "  bob smith  "
    account.tags = ["a", "b"]
    print(account)
    for bad in (-1, -20):
        try:
            account.balance = bad
        except ValidationError as error:
            print(error)
    account.balance += 3
    account.owner += " jr"
    try:
        account.balance -= 100
    except ValidationError as error:
        print(error)
    try:
        account.owner = "x"
    except ValidationError as error:
        print(error)
    print(account)


if __name__ == "__main__":
    main()

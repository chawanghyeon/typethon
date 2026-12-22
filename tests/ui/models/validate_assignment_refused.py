from pydantic import BaseModel, ConfigDict, model_validator


class Account(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    balance: int


class Checked(BaseModel):
    model_config = ConfigDict(validate_assignment=True)

    low: int
    high: int

    @model_validator(mode="after")
    def ordered(self) -> "Checked":
        if self.low > self.high:
            raise ValueError("low is above high")
        return self


def main() -> None:
    account = Account(balance=1)
    account.balance += 1
    print(account, Checked(low=1, high=2))


if __name__ == "__main__":
    main()

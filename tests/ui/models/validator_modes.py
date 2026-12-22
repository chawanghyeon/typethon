from pydantic import BaseModel, field_validator


class Item(BaseModel):
    name: str

    @field_validator("name", mode="wrap")
    @classmethod
    def wrapped(cls, v: str) -> str:
        return v


def main() -> None:
    print(repr(Item(name="a")))


if __name__ == "__main__":
    main()

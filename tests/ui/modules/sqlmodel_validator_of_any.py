from typing import Any

from pydantic import field_validator
from sqlmodel import Field, SQLModel


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str

    @field_validator("name", mode="before")
    @classmethod
    def as_text(cls, value: Any) -> Any:
        return str(value)


def main() -> None:
    print(Hero(name="ann").name)


if __name__ == "__main__":
    main()

from typing import Any

from pydantic import field_validator
from sqlmodel import Field, SQLModel


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str

    @field_validator("name")
    @classmethod
    def tidy(cls, value: str) -> str:
        return value.strip()


def made(given: dict[str, Any]) -> Hero:
    return Hero(**given)


def main() -> None:
    print(made({"name": "ann"}).name)


if __name__ == "__main__":
    main()

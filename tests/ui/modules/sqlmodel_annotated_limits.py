from typing import Annotated

from sqlmodel import Field, SQLModel


class Item(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    stock: Annotated[int, Field(ge=0)] = 0


def main() -> None:
    print(Item(stock=-5).stock)


if __name__ == "__main__":
    main()

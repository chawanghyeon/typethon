from typing import Any, Self

from sqlmodel import Field, SQLModel

from typethon import inout


class HeroBase(SQLModel):
    name: str
    slug: str = ""

    def model_post_init(self: inout[Self], context: Any) -> None:
        self.slug = self.name.lower()


class Hero(HeroBase, table=True):
    id: int | None = Field(default=None, primary_key=True)


def main() -> None:
    print(HeroBase(name="Deadpond").slug)


if __name__ == "__main__":
    main()

import os

from sqlmodel import Field, SQLModel, create_engine


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str


engine = create_engine("postgresql+psycopg://postgres@localhost/db")


def main() -> None:
    other = create_engine(f"mysql://{os.environ['HOST']}/db")
    SQLModel.metadata.create_all(engine)
    SQLModel.metadata.create_all(other)


if __name__ == "__main__":
    main()

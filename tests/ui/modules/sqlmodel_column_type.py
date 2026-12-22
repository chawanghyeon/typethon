from sqlmodel import Field, Session, SQLModel, create_engine, select


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    age: int | None = None


class Team(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    tags: list[str]


def main() -> None:
    engine = create_engine("sqlite:///heroes.db")
    SQLModel.metadata.create_all(engine)


if __name__ == "__main__":
    main()

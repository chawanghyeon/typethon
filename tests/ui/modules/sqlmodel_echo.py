from sqlmodel import Field, Session, SQLModel, create_engine, select


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    age: int | None = None


engine = create_engine("sqlite:///heroes.db", echo=True)


def main() -> None:
    SQLModel.metadata.create_all(engine)


if __name__ == "__main__":
    main()

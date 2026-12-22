from sqlmodel import Field, Session, SQLModel, create_engine, select


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    age: int | None = None


def main() -> None:
    engine = create_engine("sqlite:///heroes.db")
    with Session(engine) as session:
        found = session.exec(select(Hero).where(Hero.age > 1 and Hero.name == "x")).all()
        print(len(found))


if __name__ == "__main__":
    main()

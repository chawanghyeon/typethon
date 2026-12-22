from sqlmodel import Field, Session, SQLModel, create_engine, select


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    age: int | None = None


def main() -> None:
    engine = create_engine("sqlite:///heroes.db")
    with Session(engine) as session:
        names = session.exec(select(Hero).group_by(Hero.name)).all()
        print(len(names))


if __name__ == "__main__":
    main()

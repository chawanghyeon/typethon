from sqlmodel import Field, Session, SQLModel, create_engine, select


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    age: int | None = None


def rename(session: Session) -> None:
    hero = session.get(Hero, 1)
    if hero is not None:
        hero.name = "Spider-Man"
        session.commit()


def main() -> None:
    engine = create_engine("sqlite:///heroes.db")
    with Session(engine) as session:
        rename(session)


if __name__ == "__main__":
    main()

import tempfile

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
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/heroes.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(Hero(name="Spider-Boy"))
            session.commit()
            rename(session)
        with Session(engine) as session:
            print([hero.name for hero in session.exec(select(Hero)).all()])


if __name__ == "__main__":
    main()

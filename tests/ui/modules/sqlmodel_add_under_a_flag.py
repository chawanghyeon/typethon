import tempfile

from sqlmodel import Field, Session, SQLModel, create_engine, select


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    age: int = 0


def update(session: Session, key: int, name: str | None) -> None:
    hero = session.get(Hero, key)
    if hero is None:
        return
    changed = False
    if name is not None:
        hero.name = name
        changed = True
    if changed:
        session.add(hero)
        session.commit()


def birthday(session: Session, key: int, store: bool) -> None:
    hero = session.get(Hero, key)
    if hero is None:
        return
    hero.age += 1
    if store:
        session.add(hero)
    session.commit()


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/heroes.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(Hero(name="Ann"))
            session.commit()
            update(session, 1, None)
            update(session, 1, "Bea")
            birthday(session, 1, True)
        with Session(engine) as session:
            print([(hero.name, hero.age) for hero in session.exec(select(Hero)).all()])


if __name__ == "__main__":
    main()

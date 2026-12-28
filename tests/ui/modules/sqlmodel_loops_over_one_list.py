import tempfile

from sqlmodel import Field, Session, SQLModel, create_engine, select


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    age: int = 0


def stops(session: Session) -> None:
    heroes = session.exec(select(Hero)).all()
    for hero in heroes:
        hero.age += 1
    for hero in heroes:
        if hero.age > 2:
            break
        session.add(hero)
    session.commit()


def some(session: Session) -> None:
    heroes = session.exec(select(Hero)).all()
    for hero in heroes:
        hero.age += 10
    for hero in heroes:
        if hero.name != "Ann":
            session.add(hero)
    session.commit()


def asks_between(session: Session) -> None:
    heroes = session.exec(select(Hero)).all()
    for hero in heroes:
        hero.age += 100
    print(len(session.exec(select(Hero).where(Hero.age > 100)).all()))
    for hero in heroes:
        session.add(hero)
    session.commit()


def other_list(session: Session) -> None:
    heroes = session.exec(select(Hero)).all()
    for hero in heroes:
        hero.age += 1000
    heroes = session.exec(select(Hero)).all()
    for hero in heroes:
        session.add(hero)
    session.commit()


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/heroes.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(Hero(name="Ann"))
            session.add(Hero(name="Bea", age=3))
            session.commit()
            stops(session)
            some(session)
            asks_between(session)
            other_list(session)
        with Session(engine) as session:
            print([(hero.name, hero.age) for hero in session.exec(select(Hero)).all()])


if __name__ == "__main__":
    main()

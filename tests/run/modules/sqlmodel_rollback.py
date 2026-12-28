import tempfile

from sqlmodel import Field, Session, SQLModel, create_engine, select


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    age: int = 0


def refreshed(session: Session) -> None:
    hero = session.get(Hero, 1)
    if hero is None:
        return
    hero.name = "Bo"
    hero.age += 1
    session.add(hero)
    session.flush()
    session.rollback()
    session.refresh(hero)
    print(hero.name, hero.age)
    hero.age += 1
    session.add(hero)
    session.commit()
    print(hero.name, hero.age)


def asked_again(session: Session) -> None:
    hero = session.get(Hero, 1)
    if hero is not None:
        hero.name = "Cy"
        session.add(hero)
        session.rollback()
        hero = session.get(Hero, 1)
    if hero is not None:
        print(hero.name, hero.age)


def never_stored(session: Session) -> None:
    hero = Hero(name="Di")
    session.add(hero)
    hero.age = 5
    session.add(hero)
    session.rollback()
    print(hero.name, hero.age)


def allowed(age: int) -> int:
    if age > 5:
        raise ValueError("too old")
    return age


def never_committed(session: Session) -> None:
    hero = Hero(name="Fay")
    session.add(hero)
    hero.age = 6
    session.add(hero)
    try:
        print(allowed(hero.age))
        session.commit()
    except ValueError:
        session.rollback()
    print(hero.name, hero.age)


def unchanged(session: Session) -> None:
    hero = session.get(Hero, 1)
    session.add(Hero(name="Ed"))
    session.rollback()
    if hero is not None:
        print(hero.name, hero.age)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/rollback.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(Hero(name="Ann", age=30))
            session.commit()
            refreshed(session)
            asked_again(session)
            print([hero.age for hero in session.exec(select(Hero)).all()])
            never_stored(session)
            never_committed(session)
            unchanged(session)


if __name__ == "__main__":
    main()

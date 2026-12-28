import tempfile

from sqlmodel import Field, Session, SQLModel, create_engine, select


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(unique=True)
    age: int = 0


def rename(session: Session, key: int, name: str) -> bool:
    hero = session.get(Hero, key)
    if hero is None:
        return False
    hero.name = name
    try:
        session.add(hero)
        session.commit()
    except Exception:
        return False
    return True


def older(session: Session, first: int, second: int) -> str:
    one = session.get(Hero, first)
    two = session.get(Hero, second)
    if one is None or two is None:
        return "missing"
    one.age += 1
    two.age += 2
    try:
        session.add_all([one, two])
        session.commit()
    except Exception as e:
        return type(e).__name__
    return "older"


def birthday(session: Session) -> None:
    heroes = session.exec(select(Hero).order_by(Hero.id)).all()  # type: ignore
    for hero in heroes:
        hero.age += 1
    print(sum(hero.age for hero in heroes))
    for hero in heroes:
        session.add(hero)
    session.commit()


def numbered(session: Session) -> None:
    heroes = session.exec(select(Hero).order_by(Hero.id)).all()  # type: ignore
    for i, hero in enumerate(heroes):
        if hero.age > 40:
            hero.name = f"{hero.name} {i + 1}"
    for each in heroes:
        session.add(each)
        session.add(Hero(name=f"child of {each.name}"))
    session.commit()


def show(session: Session) -> None:
    for hero in session.exec(select(Hero).order_by(Hero.id)).all():  # type: ignore
        print(hero.id, hero.name, hero.age)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/heroes.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(Hero(name="Ann", age=30))
            session.add(Hero(name="Bea", age=40))
            session.commit()
        with Session(engine) as session:
            print(rename(session, 1, "Cat"), rename(session, 9, "Dan"))
            print(older(session, 1, 2), older(session, 1, 9))
        with Session(engine) as session:
            print(rename(session, 1, "Bea"))
        with Session(engine) as session:
            birthday(session)
            numbered(session)
        with Session(engine) as session:
            show(session)


if __name__ == "__main__":
    main()

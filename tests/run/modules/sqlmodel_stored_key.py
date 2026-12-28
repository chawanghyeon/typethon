import tempfile

from sqlmodel import Field, Session, SQLModel, create_engine, select


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str


class Jar(SQLModel, table=True):
    code: str = Field(primary_key=True)
    grams: int = 0


def shown(session: Session) -> None:
    heroes = [f"{hero.id} {hero.name}" for hero in session.exec(select(Hero).order_by(Hero.name)).all()]
    print(heroes, [f"{jar.code} {jar.grams}" for jar in session.exec(select(Jar).order_by(Jar.code)).all()])


def add_hero(session: Session, id: int, name: str) -> str:
    try:
        session.add(Hero(id=id, name=name))
        session.commit()
        return "stored"
    except Exception:
        session.rollback()
        return "conflict"


def add_jar(session: Session, code: str, grams: int) -> str:
    try:
        session.add(Jar(code=code, grams=grams))
        session.commit()
        return "stored"
    except Exception:
        session.rollback()
        return "conflict"


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/stored.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            print(add_hero(session, 1, "first"), add_jar(session, "a", 1))
        with Session(engine) as session:
            print(add_hero(session, 1, "second"), add_jar(session, "a", 2))
            shown(session)
        with Session(engine) as session:
            hero = Hero(name="third")
            session.add(hero)
            session.commit()
            hero.name = "renamed"
            session.add(hero)
            session.commit()
            jar = Jar(code="b")
            session.add(jar)
            session.commit()
            jar.grams = 7
            session.add(jar)
            session.commit()
            shown(session)
            kept = session.exec(select(Jar).where(Jar.code == "a")).one()
            kept.grams = 9
            session.add(kept)
            found = session.get(Hero, 1)
            if found is not None:
                found.name = "found"
                session.add(found)
            session.commit()
            shown(session)
            again = session.get(Jar, "a")
            print(again is not None and again == Jar(code="a", grams=9))


if __name__ == "__main__":
    main()

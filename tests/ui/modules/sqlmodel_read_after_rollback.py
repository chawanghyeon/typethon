from sqlmodel import Field, Session, SQLModel, create_engine, select


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    age: int = 0


def older(session: Session) -> None:
    hero = session.get(Hero, 1)
    if hero is None:
        return
    hero.age += 1
    session.add(hero)
    session.rollback()
    print(hero.id, hero.age)


def renamed(session: Session, name: str) -> str:
    hero = session.exec(select(Hero)).one()
    try:
        hero.name = name
        session.add(hero)
        session.commit()
    except ValueError:
        session.rollback()
    return hero.name


def all_older(session: Session) -> None:
    heroes = session.exec(select(Hero)).all()
    for hero in heroes:
        hero.age += 1
        session.add(hero)
    session.rollback()
    print([hero.age for hero in heroes])


def main() -> None:
    engine = create_engine("sqlite:///heroes.db")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        older(session)
        print(renamed(session, "Bo"))
        all_older(session)


if __name__ == "__main__":
    main()

import tempfile

from sqlmodel import Field, Session, SQLModel, col, create_engine, select


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    age: int | None = Field(default=None, index=True)


def same_age(session: Session, hero: Hero) -> list[str]:
    found = session.exec(select(Hero).where(Hero.age == hero.age).order_by(col(Hero.id))).all()
    return [h.name for h in found]


def other_age(session: Session, hero: Hero) -> list[str]:
    found = session.exec(select(Hero).where(hero.age != Hero.age).order_by(col(Hero.id))).all()
    return [h.name for h in found]


def aged(session: Session, age: int | None) -> list[str]:
    query = select(Hero).where((Hero.age == age) | (Hero.name == "Zed")).order_by(col(Hero.id))
    found = session.exec(query).all()
    return [h.name for h in found]


def not_aged(session: Session, age: int | None) -> list[str]:
    query = select(Hero).where(~(col(Hero.age) == age), Hero.name != "Zed").order_by(col(Hero.id))
    found = session.exec(query).all()
    return [h.name for h in found]


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/none_values.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(Hero(name="Ann"))
            session.add(Hero(name="Bo", age=30))
            session.add(Hero(name="Cy", age=40))
            session.add(Hero(name="Zed", age=50))
            session.commit()
            for hero in [Hero(name="x"), Hero(name="y", age=30), Hero(name="z", age=99)]:
                print(same_age(session, hero), other_age(session, hero))
            print(aged(session, None), aged(session, 40), not_aged(session, None), not_aged(session, 40))


if __name__ == "__main__":
    main()

import os

from sqlmodel import Field, Session, SQLModel, col, create_engine, select


class Team(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True, unique=True)


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True)
    secret_name: str
    age: int | None = Field(default=None, index=True)
    team_id: int | None = Field(default=None, foreign_key="team.id")


def show(hero: Hero) -> str:
    return f"{hero.id} {hero.name} {hero.secret_name} {hero.age} {hero.team_id}"


def names(session: Session, minimum: int) -> list[str]:
    statement = select(Hero).where(col(Hero.age) > minimum).order_by(col(Hero.id))
    found: list[str] = []
    for hero in session.exec(statement):
        found.append(hero.name)
    return found


def fill(session: Session) -> None:
    session.add(Team(name="Preventers"))
    session.add(Team(name="Z-Force"))
    session.commit()
    session.add(Hero(name="Deadpond", secret_name="Dive Wilson", team_id=2))
    session.add(Hero(name="Spider-Boy", secret_name="Pedro Parqueador", age=18))
    session.add(Hero(name="Rusty-Man", secret_name="Tommy Sharp", age=48, team_id=1))
    session.commit()


def queries(session: Session) -> None:
    for hero in session.exec(select(Hero).order_by(col(Hero.name))).all():
        print(show(hero))
    for team in session.exec(select(Team).order_by(col(Team.name))).all():
        print(team.id, team.name)
    oldest = session.exec(select(Hero).where(col(Hero.age) >= 18).order_by(col(Hero.age).desc()).limit(1)).all()
    print(len(oldest), oldest[0].name)
    skipped = session.exec(select(Hero).order_by(col(Hero.id)).offset(1)).all()
    print([hero.name for hero in skipped])
    limit = 2
    page = session.exec(select(Hero).order_by(col(Hero.id)).offset(1).limit(limit)).all()
    print(len(page))
    picked = session.exec(
        select(Hero).where(col(Hero.name).in_(["Deadpond", "Rusty-Man"])).order_by(col(Hero.id))
    ).all()
    print([hero.id for hero in picked])
    extremes = session.exec(
        select(Hero).where((col(Hero.age) < 20) | (col(Hero.age) > 40)).order_by(col(Hero.id))
    ).all()
    print([hero.id for hero in extremes])
    nameless = session.exec(select(Hero).where(col(Hero.age).is_(None))).first()
    if nameless is not None:
        print(nameless.name)
    starts = session.exec(select(Hero).where(col(Hero.name).startswith("S"))).all()
    print([hero.name for hero in starts])
    print(session.exec(select(Hero).where(col(Hero.name) == "Nobody")).first() is None)
    only = session.exec(select(Hero).where(col(Hero.name) == "Rusty-Man")).one()
    print(only.id)
    try:
        print(session.exec(select(Hero).where(col(Hero.name) == "Nobody")).one().id)
    except Exception:
        print("no row")


def changes(session: Session) -> None:
    spider = session.get(Hero, 2)
    if spider is None:
        raise ValueError("missing")
    spider.age = 19
    spider.name = "Spider-Man"
    session.add(spider)
    session.commit()
    session.refresh(spider)
    print(show(spider))
    again = session.get(Hero, 2)
    if again is not None:
        print(again.name)
    doomed = session.get(Hero, 1)
    if doomed is not None:
        session.delete(doomed)
        session.commit()
    print(len(session.exec(select(Hero)).all()), session.get(Hero, 1) is None)
    print(names(session, 10))


def undone(session: Session) -> None:
    session.add(Hero(name="Ghost", secret_name="Unknown"))
    session.rollback()
    print(len(session.exec(select(Hero)).all()))
    try:
        session.add(Team(name="Z-Force"))
        session.commit()
    except Exception:
        session.rollback()
        print("conflict")
    print(len(session.exec(select(Team)).all()))


def main() -> None:
    path = f"/tmp/sqlmodel_heroes_{os.getpid()}.db"
    engine = create_engine(f"sqlite:///{path}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        fill(session)
        queries(session)
        changes(session)
        undone(session)
    os.remove(path)


if __name__ == "__main__":
    main()

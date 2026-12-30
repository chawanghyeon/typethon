import tempfile

from sqlmodel import Field, Session, SQLModel, col, create_engine, or_, select


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    age: int
    power: float = 1.0
    team: str | None = None
    active: bool = True


def low() -> int:
    print("low")
    return 35


def found(session: Session, name: str | None, team: str | None, active: bool | None, page: int | None) -> list[str]:
    words = ["Bo", "Zo"] if page == 7 else []
    query = select(Hero)
    if name is not None:
        query = query.where(col(Hero.name).contains(name))
    if team:
        query = query.where(or_(Hero.team == team, col(Hero.team).is_(None)), Hero.power <= 2)
    if active is not None:
        query = query.where(Hero.active == active)
    for word in words:
        query = query.where(Hero.name != word)
    every = query
    query = query.order_by(col(Hero.age).desc(), col(Hero.name)).offset(page if page != 7 else 1).limit(2)
    print(len(session.exec(every).all()), len(session.exec(every.limit(page)).all()))
    return [h.name for h in session.exec(query).all()]


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/q.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(Hero(name="Bo", age=30, team="red"))
            session.add(Hero(name="Cy", age=40, power=3.5, active=False))
            session.add(Hero(name="Zed", age=50))
            session.add(Hero(name="Zo", age=50, team="blue", power=0.5))
            session.commit()
            print(found(session, None, None, None, None))
            print(found(session, "o", None, None, 0))
            print(found(session, None, "red", True, 1))
            print(found(session, None, None, False, None))
            print(found(session, None, None, None, 7))
            limit = low()
            older = select(Hero).where(Hero.age > limit)
            limit = 99
            query = older.where(Hero.active == True) if limit > 50 else older  # noqa: E712
            first = session.exec(query.order_by(col(Hero.name).desc())).first()
            print(first.name if first is not None else "none", len(session.exec(older).all()))
            query = select(Hero).where(Hero.age > low()).limit(3)
            print([h.name for h in session.exec(query)], [h.name for h in session.exec(query.limit(1))])
            print(session.exec(query.where(Hero.name == "nobody")).one_or_none() is None)
            team: str | None = None
            query = query.where(Hero.team == team)
            print([h.name for h in session.exec(query)])


if __name__ == "__main__":
    main()

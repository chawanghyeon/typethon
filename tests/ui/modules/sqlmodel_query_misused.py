from sqlmodel import Field, Session, SQLModel, create_engine, select


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str


class Team(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str


def names(session: Session, given: str | None) -> list[str]:
    query = select(Hero)
    if given is not None:
        query = query.where(Hero.name == given)
    print(query)
    return [h.name for h in session.exec(query.distinct()).all()]


def both(session: Session, teams: bool) -> int:
    query = select(Hero)
    if teams:
        query = select(Team)
    return len(session.exec(query).all())


def main() -> None:
    engine = create_engine("sqlite:///misused.db")
    with Session(engine) as session:
        print(names(session, None), both(session, True))


if __name__ == "__main__":
    main()

import tempfile

from sqlmodel import Field, Session, SQLModel, col, create_engine, select


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    team: str | None = None


def named(session: Session, names: list[str], ids: set[int]) -> list[str]:
    query = select(Hero).where(col(Hero.name).in_(names))
    if ids:
        query = query.where(col(Hero.id).not_in(ids))
    return [h.name for h in session.exec(query.order_by(col(Hero.name))).all()]


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/q.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            for name in ("Bo", "Zoé 😀", 'q"\\\n', "Cy"):
                session.add(Hero(name=name, team="red" if name == "Bo" else None))
            session.commit()
            print(named(session, ["Bo", "Zoé 😀", 'q"\\\n', "x"], set()))
            print(named(session, ["Bo", "Cy"], {1, 9}), named(session, [], {1}))
            found = session.exec(select(Hero).where(col(Hero.id).in_([h for h in range(1, 3)]))).all()
            print(
                [h.name for h in found], len(session.exec(select(Hero).where(col(Hero.team).in_(["red", "x"]))).all())
            )
            teams: list[str] = []
            print(len(session.exec(select(Hero).where(col(Hero.team).not_in(teams))).all()))
            print(len(session.exec(select(Hero).where(col(Hero.team).in_([]))).all()))


if __name__ == "__main__":
    main()

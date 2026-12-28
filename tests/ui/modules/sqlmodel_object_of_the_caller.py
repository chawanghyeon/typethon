import tempfile

from sqlmodel import Field, Session, SQLModel, create_engine, select

from typethon import inout


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str


def create(session: Session, given: inout[Hero]) -> None:
    given.name = given.name.strip()
    session.add(Hero(name=given.name))
    session.commit()


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/heroes.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            given = Hero(name=" Ann ")
            create(session, given)
        with Session(engine) as session:
            print([hero.name for hero in session.exec(select(Hero)).all()])


if __name__ == "__main__":
    main()

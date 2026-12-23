import tempfile
from typing import Self

from sqlmodel import Field, Session, SQLModel, col, create_engine, select

from typethon import inout


class Hero(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str
    age: int


class Limits:
    def __init__(self) -> None:
        self.asked: int = 0
        self.oldest: int = 45

    @property
    def youngest(self: inout[Self]) -> int:
        self.asked += 1
        print("youngest", self.asked)
        return 35


def picked(session: Session, limits: inout[Limits]) -> None:
    query = select(Hero).where(Hero.age > limits.youngest, Hero.age < limits.oldest).order_by(col(Hero.id))
    limits.oldest = 99
    print("built")
    print([h.name for h in session.exec(query).all()])
    print([h.name for h in session.exec(query).all()])


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/query_held.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            for name, age in [("Bo", 30), ("Cy", 40), ("Zed", 50)]:
                session.add(Hero(name=name, age=age))
            session.commit()
            picked(session, Limits())


if __name__ == "__main__":
    main()

import tempfile
from typing import Self

from sqlmodel import Field, Session, SQLModel, create_engine, select

from typethon import inout


class Item(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    label: str
    stock: int = 0

    def restock(self: inout[Self], count: int) -> None:
        self.stock += count


def relabel(item: inout[Item], label: str) -> None:
    item.label = label


def newest(session: Session, key: int) -> Item:
    item = session.get(Item, key)
    if item is None:
        raise ValueError("missing")
    return item


def fresh(session: Session) -> None:
    item = Item(label="nail")
    session.add(item)
    item.label = "screw"
    item.stock += 7
    session.commit()


def looped(session: Session) -> None:
    for item in session.exec(select(Item).order_by(Item.label)).all():
        session.add(item)
        item.stock += 100
    session.commit()


def called(session: Session) -> None:
    item = newest(session, 1)
    relabel(item, "bolt")
    session.commit()


def branched(session: Session, more: bool) -> None:
    item = session.get(Item, 1)
    if item is None:
        return
    if more:
        item.restock(3)
    else:
        session.add(item)
    session.commit()


def asked(session: Session) -> None:
    item = session.get(Item, 1)
    if item is not None:
        item.stock = 5000
        print([other.stock for other in session.exec(select(Item)).all()])
        session.add(item)
        session.commit()


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/items.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            fresh(session)
            looped(session)
            called(session)
            branched(session, True)
            asked(session)
        with Session(engine) as session:
            stored = newest(session, 1)
            print(stored.label, stored.stock)


if __name__ == "__main__":
    main()

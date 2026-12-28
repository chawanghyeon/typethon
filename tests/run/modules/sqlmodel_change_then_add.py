import tempfile

from sqlmodel import Field, Session, SQLModel, create_engine, select

from typethon import inout


class Item(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    label: str
    stock: int = 0


class Shelf(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    room: int = 0


def relabel(item: inout[Item], label: str) -> None:
    item.label = label


def changed_again(session: Session) -> None:
    item = Item(label="nail", stock=5)
    session.add(item)
    item.stock += 7
    relabel(item, "screw")
    session.add(item)
    session.commit()


def in_loops(session: Session) -> None:
    for i, item in enumerate(session.exec(select(Item).order_by(Item.id)).all()):  # type: ignore
        if item.stock > 100:
            continue
        item.stock += i + 1
        session.add(item)
    for item in session.exec(select(Item).order_by(Item.id)).all():  # type: ignore
        if item.label == "screw":
            item.label = "bolt"
            session.add(item)
            break
    session.commit()


def in_branches(session: Session, key: int) -> bool:
    item = session.get(Item, key)
    if item is None:
        return False
    if item.stock > 10:
        item.stock = 10
    else:
        item.stock = 0
    try:
        item.label = item.label.upper()
        session.add(item)
        session.commit()
    except ValueError:
        session.rollback()
        return False
    return True


def asks_first(session: Session, item: inout[Item]) -> bool:
    item.label = item.label.strip()
    if session.exec(select(Item).where(Item.label == item.label)).first() is not None:
        return False
    session.add(item)
    session.commit()
    return True


def asks_another_table(session: Session) -> None:
    item = session.get(Item, 1)
    if item is not None:
        item.label = "hook"
        item.stock = len(session.exec(select(Shelf)).all())
        session.add(item)
    session.commit()


def saved(session: Session, item: inout[Item]) -> None:
    session.add(item)
    session.commit()


def show(session: Session) -> None:
    for item in session.exec(select(Item).order_by(Item.id)).all():  # type: ignore
        print(item.id, item.label, item.stock)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/items.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            changed_again(session)
            session.add(Item(label="rope"))
            session.commit()
            show(session)
            in_loops(session)
            show(session)
            print(in_branches(session, 1), in_branches(session, 2), in_branches(session, 3))
            show(session)
            for label in ["tack ", " tack"]:
                item = Item(label=label)
                print(asks_first(session, item))
            asks_another_table(session)
            nail = session.get(Item, 2)
            if nail is not None:
                nail.stock = 8
                saved(session, nail)
            show(session)
        with Session(engine) as session:
            for item in session.exec(select(Item).order_by(Item.id)).all():  # type: ignore
                item.label = item.label.upper()
                print(item.label)
        with Session(engine) as session:
            last = session.get(Item, 2)
        if last is not None:
            last.label = "local"
            print(last.label)


if __name__ == "__main__":
    main()

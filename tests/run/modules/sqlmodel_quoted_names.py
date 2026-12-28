import os
import sqlite3

from sqlmodel import Field, Session, SQLModel, create_engine, select


class User(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(index=True)


class Order(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    group: str = Field(index=True)
    userId: int | None = Field(default=None, foreign_key="user.id")
    select: int = Field(default=0, unique=True)


class Line(SQLModel, table=True):
    __tablename__ = "Order Lines"
    key: str = Field(primary_key=True)
    order: int | None = Field(default=None, foreign_key="order.id")


def orders(session: Session) -> None:
    for order in session.exec(select(Order).where(Order.group == "b").order_by(Order.select)):  # type: ignore
        print(order.id, order.group, order.userId, order.select)


def main() -> None:
    path = f"/tmp/sqlmodel_quoted_names_{os.getpid()}.db"
    engine = create_engine(f"sqlite:///{path}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(User(name="Ann"))
        session.add(Order(group="a", userId=1, select=3))
        session.add(Order(group="b", userId=1, select=2))
        session.add(Order(group="b", select=1))
        session.add(Line(key="first", order=2))
        session.commit()
        orders(session)
        found = session.get(Order, 2)
        if found is not None:
            found.group = "c"
            session.add(found)
            session.commit()
        orders(session)
        line = session.get(Line, "first")
        if line is not None:
            print(line.key, line.order)
            session.delete(line)
            session.commit()
        print(len(session.exec(select(Line)).all()))
    conn = sqlite3.connect(path)
    query = "SELECT name FROM sqlite_master WHERE sql LIKE '%\"%' ORDER BY name"
    rows: list[tuple[str]] = conn.execute(query).fetchall()
    for row in rows:
        print(row[0])
    conn.close()
    os.remove(path)


if __name__ == "__main__":
    main()

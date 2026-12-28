import tempfile

from sqlmodel import Field, Session, SQLModel, col, create_engine, select


class User(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(index=True, unique=True)
    fullName: str = "nobody"


class Order(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    group: str = Field(index=True)
    index: int = Field(default=0, unique=True)
    user_id: int | None = Field(default=None, foreign_key="user.id")


class Line(SQLModel, table=True):
    __tablename__ = 'Order "Lines"'
    id: int | None = Field(default=None, primary_key=True)
    limit: int = 1
    order_id: int | None = Field(default=None, foreign_key="order.id")


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/names.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(User(email="ann@example.com", fullName="Ann"))
            session.commit()
            for index, group in enumerate(["b", "a", "b"]):
                session.add(Order(group=group, index=index, user_id=1))
            session.commit()
            session.add(Line(order_id=2))
            session.commit()
            query = select(Order).where(Order.group == "b", col(Order.index) >= 0).order_by(col(Order.index).desc())
            print([(order.id, order.group, order.index) for order in session.exec(query).all()])
            user = session.exec(select(User).where(User.fullName == "Ann")).one()
            user.fullName = "Ann Lee"
            session.add(user)
            order = session.get(Order, 2)
            if order is not None:
                session.delete(order)
            session.commit()
            session.refresh(user)
            print(user.id, user.email, user.fullName, len(session.exec(select(Order)).all()))
            print([(line.id, line.limit, line.order_id) for line in session.exec(select(Line)).all()])
        SQLModel.metadata.drop_all(engine)


if __name__ == "__main__":
    main()

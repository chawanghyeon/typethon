import tempfile

from sqlmodel import Field, Session, SQLModel, col, create_engine, select


class Item(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str


def page(session: Session, limit: int | None = None, offset: int | None = None) -> list[str]:
    found = session.exec(select(Item).order_by(col(Item.id)).offset(offset).limit(limit)).all()
    return [item.name for item in found]


def first(session: Session, limit: int | None) -> list[str]:
    return [item.name for item in session.exec(select(Item).order_by(col(Item.id)).limit(limit)).all()]


def after(session: Session, offset: int | None) -> list[str]:
    return [item.name for item in session.exec(select(Item).order_by(col(Item.id)).offset(offset)).all()]


def every(session: Session) -> list[str]:
    return [item.name for item in session.exec(select(Item).order_by(col(Item.id)).limit(None).offset(None)).all()]


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/no_limit.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            for name in ["a", "b", "c"]:
                session.add(Item(name=name))
            session.commit()
            print(first(session, 2), first(session, None), first(session, 0))
            print(page(session, 1, 1), page(session, None, 1), page(session, 2, None), page(session))
            print(after(session, 2), after(session, None), every(session))


if __name__ == "__main__":
    main()

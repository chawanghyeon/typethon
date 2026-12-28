import tempfile
from typing import Annotated

from sqlmodel import Field, Session, SQLModel, create_engine, select


class Item(SQLModel, table=True):
    id: Annotated[int | None, Field(primary_key=True)] = None
    code: Annotated[str, Field(unique=True)]
    stock: Annotated[int, Field(index=True)] = 3


class ItemCreate(SQLModel):
    code: Annotated[str, Field(max_length=3)]
    stock: Annotated[int, Field(ge=0)] = 1


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/annotated.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(Item(code="abc"))
            session.add(Item(code=ItemCreate(code="de").code, stock=-5))
            session.commit()
            for item in session.exec(select(Item).order_by(Item.code)).all():
                print(item.id, item.code, item.stock)
            session.add(Item(code="abc"))
            try:
                session.commit()
            except Exception:
                session.rollback()
                print("taken")


if __name__ == "__main__":
    main()

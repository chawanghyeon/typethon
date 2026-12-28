import tempfile

from sqlmodel import Field, Session, SQLModel, create_engine, select


class Tag(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    word: str


def one(session: Session) -> str:
    try:
        return session.exec(select(Tag).where(Tag.word == "x")).one().word
    except Exception as e:
        return str(e)


def one_or_none(session: Session) -> str:
    try:
        tag = session.exec(select(Tag).where(Tag.word == "x")).one_or_none()
        return "none" if tag is None else tag.word
    except Exception as e:
        return str(e)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/counts.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            for _ in range(3):
                print(one(session), "|", one_or_none(session))
                session.add(Tag(word="x"))
                session.commit()


if __name__ == "__main__":
    main()

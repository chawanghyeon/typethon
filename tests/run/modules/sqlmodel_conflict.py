import tempfile

from sqlmodel import Field, Session, SQLModel, create_engine, select

from typethon import inout


class Account(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    email: str = Field(unique=True)


class Jar(SQLModel, table=True):
    code: str = Field(primary_key=True)
    grams: int = 0


def stored(session: Session, jar: inout[Jar]) -> bool:
    session.add(jar)
    try:
        session.commit()
    except Exception:
        session.rollback()
        return False
    return True


def jar_of(session: Session, code: str) -> Jar:
    jar = session.get(Jar, code)
    if jar is None:
        raise KeyError(code)
    return jar


def jars(session: Session) -> None:
    taken = Jar(code="a", grams=2)
    print(stored(session, taken), stored(session, taken))
    kept = jar_of(session, "a")
    session.add(Account(email="a"))
    kept.grams = 5
    print(stored(session, kept))
    kept.grams = 6
    print(stored(session, kept), [f"{jar.code} {jar.grams}" for jar in session.exec(select(Jar)).all()])


def register(session: Session, *emails: str) -> bool:
    for email in emails:
        session.add(Account(email=email))
    try:
        session.commit()
    except Exception:
        session.rollback()
        return False
    return True


def flushed(session: Session, email: str) -> bool:
    session.add(Account(email=email))
    try:
        session.flush()
    except Exception:
        session.rollback()
        return False
    return True


def read(session: Session, email: str) -> int:
    session.add(Account(email=email))
    try:
        return len(session.exec(select(Account)).all())
    except Exception:
        session.rollback()
        return -1


def shown(session: Session) -> None:
    print([account.email for account in session.exec(select(Account).order_by(Account.email)).all()])


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/accounts.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            print(register(session, "a"), register(session, "a"), register(session, "b"))
            shown(session)
            print(register(session, "c", "a", "d"))
            shown(session)
            print(flushed(session, "b"), flushed(session, "e"), read(session, "a"), read(session, "f"))
            session.add(Account(email="a"))
            session.rollback()
            print(register(session, "g"))
            shown(session)
            session.add(Jar(code="a", grams=1))
            session.commit()
        with Session(engine) as session:
            jars(session)
        with Session(engine) as session:
            session.add(Account(email="a"))
        with Session(engine) as session:
            shown(session)


if __name__ == "__main__":
    main()

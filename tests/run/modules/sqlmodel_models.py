import os

from sqlmodel import Field, Session, SQLModel, col, create_engine, select


class HeroBase(SQLModel):
    name: str = Field(index=True)
    secret_name: str
    age: int | None = Field(default=None, index=True)


class Hero(HeroBase, table=True):
    id: int | None = Field(default=None, primary_key=True)


class HeroCreate(HeroBase):
    pass


class HeroUpdate(SQLModel):
    name: str | None = None
    secret_name: str | None = None
    age: int | None = None


def create_hero(session: Session, data: HeroCreate) -> int | None:
    db_hero = Hero.model_validate(data)
    session.add(db_hero)
    session.commit()
    session.refresh(db_hero)
    return db_hero.id


def patch_hero(session: Session, hero_id: int, patch: HeroUpdate) -> bool:
    db_hero = session.get(Hero, hero_id)
    if db_hero is None:
        return False
    db_hero.sqlmodel_update(patch.model_dump(exclude_unset=True))
    session.add(db_hero)
    session.commit()
    return True


def main() -> None:
    path = f"/tmp/sqlmodel_models_{os.getpid()}.db"
    engine = create_engine(f"sqlite:///{path}")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        first = create_hero(session, HeroCreate(name="Deadpond", secret_name="Dive Wilson"))
        second = create_hero(session, HeroCreate(name="Spider-Boy", secret_name="Pedro", age=18))
        print(first, second)
        print(patch_hero(session, 1, HeroUpdate(age=30)))
        print(patch_hero(session, 2, HeroUpdate(name="Spider-Man")))
        print(patch_hero(session, 9, HeroUpdate(name="Nobody")))
        for hero in session.exec(select(Hero).order_by(col(Hero.id))):
            print(hero.id, hero.name, hero.secret_name, hero.age)
    os.remove(path)


if __name__ == "__main__":
    main()

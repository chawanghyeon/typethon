import json
import sqlite3
import tempfile
from typing import Annotated, Any

from pydantic import ValidationError, field_validator
from sqlmodel import Field, Session, SQLModel, col, create_engine, select


class HeroBase(SQLModel):
    name: str = Field(index=True, min_length=2, max_length=10)
    age: int | None = Field(default=None, ge=0, le=150)
    power: float = Field(default=1.0, gt=0)


class Hero(HeroBase, table=True):
    id: int | None = Field(default=None, primary_key=True)


class HeroCreate(HeroBase):
    pass


class HeroUpdate(SQLModel):
    name: str | None = Field(default=None, min_length=2)
    age: int | None = Field(default=None, ge=0)


class Item(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    stock: Annotated[int, Field(ge=0)] = 0


class Pet(SQLModel, table=True):
    id: int | None = Field(default=None, primary_key=True)
    name: str = Field(min_length=2)

    @field_validator("name")
    @classmethod
    def lowered(cls, value: str) -> str:
        return value.lower()


def tried(folder: str) -> None:
    engine = create_engine(f"sqlite:///{folder}/h.db")
    SQLModel.metadata.create_all(engine)
    with Session(engine) as session:
        session.add(Hero(name="x", age=-5, power=-1.0))
        given = HeroCreate(name="Deadpond", age=30)
        made = Hero.model_validate(given)
        session.add(made)
        session.commit()
        session.refresh(made)
        print(made.name, made.age, made.power, made.id)
        found = session.get(Hero, 1)
        if found is not None:
            change = HeroUpdate(age=3)
            found.sqlmodel_update(change.model_dump(exclude_unset=True))
            found.power = -2.5
            session.add(found)
            session.commit()
        with sqlite3.connect(f"{folder}/h.db") as conn:
            rows: list[tuple[str]] = conn.execute("select sql from sqlite_master").fetchall()
            for row in rows:
                print("VARCHAR(10)" in row[0], "VARCHAR NOT NULL" in row[0])
        for hero in session.exec(select(Hero).order_by(col(Hero.id))).all():
            print(hero.name, hero.age, hero.power, hero.id)
    for text in ('{"name": "y"}', '{"name": "yy", "age": 151}'):
        try:
            data: Any = json.loads(text)
            print(Hero.model_validate(data).name)
        except ValidationError as e:
            print(e)
    try:
        HeroCreate(name="abcdefghijkl", power=0.0)
    except ValidationError as e:
        print(e)


def main() -> None:
    with tempfile.TemporaryDirectory() as folder:
        tried(folder)
    print(Item(stock=-5).stock)
    print(Pet(name="X").name)
    for data in ({"name": "a"}, {"name": "BB"}):
        try:
            print(Pet.model_validate(data).name)
        except ValidationError as e:
            print(e)
    try:
        print(Hero.model_validate({"name": "y", "age": 200}).name)
    except ValidationError as e:
        print(e)


if __name__ == "__main__":
    main()

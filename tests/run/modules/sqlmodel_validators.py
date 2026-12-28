import tempfile

from pydantic import ValidationError, field_validator, model_validator
from sqlmodel import Field, Session, SQLModel, create_engine, select


class HeroBase(SQLModel):
    name: str
    age: int = 0

    @field_validator("name")
    @classmethod
    def tidy(cls, value: str) -> str:
        if not value.strip():
            raise ValueError("a name is needed")
        return value.strip().title()


class Hero(HeroBase, table=True):
    id: int | None = Field(default=None, primary_key=True)

    @model_validator(mode="after")
    def told(self) -> "Hero":
        print("checked")
        return self


class HeroCreate(HeroBase):
    pass


def stored(given: HeroCreate) -> Hero:
    return Hero.model_validate(given)


def main() -> None:
    print(repr(HeroCreate(name=" ann lee ").name))
    print(repr(Hero(name=" ann lee ").name))
    print(repr(Hero(name="  ", age=3).name))
    print(repr(stored(HeroCreate(name=" bo ")).name))
    try:
        print(HeroCreate(name=" ").name)
    except ValidationError as e:
        print(e.error_count(), e.title)
    with tempfile.TemporaryDirectory() as folder:
        engine = create_engine(f"sqlite:///{folder}/validators.db")
        SQLModel.metadata.create_all(engine)
        with Session(engine) as session:
            session.add(Hero(name=" "))
            session.add(Hero(name=" cy "))
            session.commit()
        with Session(engine) as session:
            for hero in session.exec(select(Hero)).all():
                print(repr(hero.name), hero.age, hero.id)
            found = session.get(Hero, 2)
            print(None if found is None else repr(found.name))


if __name__ == "__main__":
    main()

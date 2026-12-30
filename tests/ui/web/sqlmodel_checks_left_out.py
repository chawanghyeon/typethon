from fastapi import FastAPI
from sqlmodel import Field, SQLModel

app = FastAPI()


class HeroBase(SQLModel):
    name: str = Field(min_length=2)


class Hero(HeroBase, table=True):
    id: int | None = Field(default=None, primary_key=True)


class Team(SQLModel):
    heroes: list[Hero]


@app.post("/heroes")
async def create(hero: Hero) -> HeroBase:
    return hero


@app.post("/teams")
async def create_team(team: Team | None = None) -> int:
    return len(team.heroes) if team else 0


@app.post("/texts")
async def read(text: str) -> HeroBase:
    return Hero.model_validate_json(text)

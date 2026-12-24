import os
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel, Field
from sqlmodel import Session, SQLModel, create_engine, select

from app.tables import Jar

PATH = f"/tmp/stocked_web_{os.getpid()}.db"
engine = create_engine(f"sqlite:///{PATH}")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    SQLModel.metadata.create_all(engine)
    yield
    os.remove(PATH)


def opened() -> Iterator[Session]:
    with Session(engine) as session:
        yield session


SessionDep = Annotated[Session, Depends(opened)]
app = FastAPI(lifespan=lifespan)


class JarIn(BaseModel):
    code: str = Field(min_length=2, max_length=6)
    shelf: str
    grams: int = Field(gt=0)


@app.post("/jars", status_code=201)
def add(body: JarIn, session: SessionDep) -> JarIn:
    if session.get(Jar, body.code) is not None:
        raise HTTPException(status_code=409, detail=f"{body.code} is taken")
    jar = Jar(code=body.code, shelf=body.shelf, grams=body.grams)
    session.add(jar)
    session.commit()
    session.refresh(jar)
    return JarIn(code=jar.code, shelf=jar.shelf, grams=jar.grams)


@app.get("/shelves/{shelf}")
def on_shelf(shelf: str, session: SessionDep) -> list[str]:
    query = select(Jar).where(Jar.shelf == shelf).order_by(Jar.code)
    return [f"{jar.code}: {jar.grams}" for jar in session.exec(query).all()]

from __future__ import annotations

import os
from collections.abc import AsyncIterator, Iterator
from contextlib import asynccontextmanager
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException, Query, Response, status
from fastapi.responses import JSONResponse, PlainTextResponse, RedirectResponse
from pydantic import BaseModel, ConfigDict, Field, PositiveInt
from sqlmodel import Field as Column
from sqlmodel import Session, SQLModel, col, create_engine, select


class Item(SQLModel, table=True):
    id: int | None = Column(default=None, primary_key=True)
    name: str = Column(index=True, min_length=2)
    team: str = "red"
    stock: int = Column(default=0, ge=0)


class ItemIn(BaseModel):
    model_config = ConfigDict(str_strip_whitespace=True)
    name: str = Field(min_length=2, max_length=10)
    team: str = "red"
    stock: int = Field(default=0, ge=0)
    sizes: list[PositiveInt] = []


class ItemOut(BaseModel):
    id: int
    name: str
    stock: int


class Page(BaseModel):
    total: int
    items: list[ItemOut]


PATH = f"/tmp/paged_web_{os.getpid()}.db"
engine = create_engine(f"sqlite:///{PATH}")


@asynccontextmanager
async def lifespan(app: FastAPI) -> AsyncIterator[None]:
    yield
    os.remove(PATH)


app = FastAPI(lifespan=lifespan)


def opened() -> Iterator[Session]:
    with Session(engine) as session:
        yield session


Db = Annotated[Session, Depends(opened)]


@app.post("/items", response_model=ItemOut, status_code=201)
def add(body: ItemIn, db: Db) -> Item | JSONResponse:
    found = db.exec(select(Item).where(Item.name == body.name)).first()
    if found is not None:
        return JSONResponse({"detail": "taken", "id": found.id}, status_code=409, headers={"x-name": found.name})
    item = Item(name=body.name, team=body.team, stock=body.stock + sum(body.sizes))
    db.add(item)
    db.commit()
    db.refresh(item)
    return item


@app.get("/items", response_model=Page)
def listed(
    db: Db,
    team: Annotated[list[str] | None, Query()] = None,
    at_least: Annotated[int, Query(ge=0)] = 0,
    offset: int = 0,
    limit: Annotated[int, Query(le=5)] = 2,
    order: str = "name",
) -> Page:
    query = select(Item)
    if team:
        query = query.where(col(Item.team).in_(team))
    if at_least > 0:
        query = query.where(Item.stock >= at_least)
    if order == "stock":
        query = query.order_by(col(Item.stock).desc(), col(Item.id))
    else:
        query = query.order_by(Item.name)
    rows = db.exec(query.offset(offset).limit(limit)).all()
    items = [ItemOut(id=r.id or 0, name=r.name, stock=r.stock) for r in rows]
    return Page(total=len(db.exec(query).all()), items=items)


@app.get("/items/{item_id}", response_model=ItemOut)
def one(item_id: int, db: Db, plain: bool = False) -> Item | Response:
    item = db.get(Item, item_id)
    if item is None:
        raise HTTPException(status.HTTP_404_NOT_FOUND, "no item")
    if plain:
        return PlainTextResponse(f"{item.name}: {item.stock}")
    if item.stock == 0:
        return RedirectResponse("/items", status_code=303)
    return item


SQLModel.metadata.drop_all(engine)
SQLModel.metadata.create_all(engine)

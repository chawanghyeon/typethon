from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException
from pydantic import BaseModel

from typethon import borrow, inout

app = FastAPI()


class Item(BaseModel):
    name: str
    price: float


class Store:
    def __init__(self) -> None:
        self.items: dict[str, Item] = {"pen": Item(name="pen", price=1.5)}

    def find(self, key: str) -> borrow[Item | None]:
        return self.items.get(key)

    def cheapest(self, other: Item) -> borrow[Item]:
        best = other
        for item in self.items.values():
            if item.price < best.price:
                best = item
        return best


store = Store()


def lower(shelf: inout[Store], key: str, by: float) -> bool:
    found = shelf.find(key)
    if found is None:
        return False
    found.price -= by
    return True


def named(key: str) -> str:
    return key.strip().lower()


Key = Annotated[str, Depends(named)]


@app.get("/items/{key}")
def read(key: Key) -> Item:
    found = store.find(key)
    if found is None:
        raise HTTPException(404, "no such item")
    return found


@app.post("/cheapest")
def cheapest(item: Item) -> Item:
    return store.cheapest(item)


@app.post("/echo")
def echo(item: Item) -> borrow[Item]:
    return item


@app.post("/items/{key}/lower")
def lowered(key: Key, by: float = 0.5) -> bool:
    global store
    return lower(store, key, by)

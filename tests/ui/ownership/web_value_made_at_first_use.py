from fastapi import Depends, FastAPI, Request

from typethon import borrow, inout


class Store:
    def __init__(self) -> None:
        self.names: list[str] = []


store: Store | None = None
app = FastAPI()


def get_store() -> borrow[Store]:
    global store
    if store is None:
        store = Store()
    return store


@app.get("/")
async def names(held: Store = Depends(get_store)) -> list[str]:
    return [name for name in held.names]


@app.post("/{name}")
async def add(request: Request, name: str, held: inout[Store] = Depends(get_store)) -> int:
    body = await request.body()
    held.names.append(name + body.decode())
    return len(held.names)

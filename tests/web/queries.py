from typing import Annotated

from fastapi import FastAPI, Query

app = FastAPI()

fake_items_db = [{"item_name": "Foo"}, {"item_name": "Bar"}, {"item_name": "Baz"}]


@app.get("/items/")
async def read_items(skip: int = 0, limit: int = 10) -> list[dict[str, str]]:
    return fake_items_db[skip : skip + limit]


@app.get("/search")
async def search(
    q: Annotated[str | None, Query(min_length=3, max_length=10, pattern="^[a-z]+$")] = None,
) -> dict[str, str]:
    return {"q": q or "none"}


@app.get("/tags")
async def tags(tag: Annotated[list[str] | None, Query()] = None) -> dict[str, list[str]]:
    return {"tag": tag or []}


@app.get("/numbers")
async def numbers(n: Annotated[list[int] | None, Query()] = None) -> dict[str, list[int]]:
    return {"n": n or [1, 2]}


@app.get("/flags")
async def flags(short: bool = False, verbose: bool = True) -> dict[str, bool]:
    return {"short": short, "verbose": verbose}


@app.get("/required")
async def required(needy: str, count: int) -> dict[str, str]:
    return {"needy": needy, "count": str(count)}


@app.get("/aliased")
async def aliased(item_query: Annotated[str | None, Query(alias="item-query")] = None) -> dict[str, str]:
    return {"item_query": item_query or "none"}


@app.get("/bounded/int")
async def bounded_int(n: Annotated[int, Query(ge=1, le=100)] = 1) -> dict[str, int]:
    return {"n": n}


@app.get("/bounded/float")
async def bounded_float(f: Annotated[float, Query(gt=0, lt=1)] = 0.5) -> dict[str, float]:
    return {"f": f}


@app.get("/optional")
async def optional(a: int | None = None, b: str | None = None, c: float = 1.5) -> dict[str, str]:
    return {"a": str(a), "b": str(b), "c": str(c)}

from typing import Annotated

from fastapi import FastAPI, Path, Query

app = FastAPI()


@app.get("/items/{item_id}")
async def read_items(
    item_id: Annotated[int, Path(title="The ID of the item to get")],
    q: Annotated[str | None, Query(alias="item-query")] = None,
):
    results = {"item_id": item_id}
    if q:
        return {"item_id": item_id, "q": q}
    return results


@app.get("/required-first/{item_id}")
async def read_required_first(q: str, item_id: Annotated[int, Path(title="The ID of the item to get")]):
    return {"item_id": item_id, "q": q}


@app.get("/star/{item_id}")
async def read_star(*, item_id: Annotated[int, Path(title="The ID of the item to get")], q: str):
    return {"item_id": item_id, "q": q}


@app.get("/ge/{item_id}")
async def read_ge(item_id: Annotated[int, Path(title="The ID of the item to get", ge=1)], q: str):
    return {"item_id": item_id, "q": q}


@app.get("/gt-le/{item_id}")
async def read_gt_le(item_id: Annotated[int, Path(title="The ID of the item to get", gt=0, le=1000)], q: str):
    return {"item_id": item_id, "q": q}


@app.get("/floats/{item_id}")
async def read_floats(
    *,
    item_id: Annotated[int, Path(title="The ID of the item to get", ge=0, le=1000)],
    q: str,
    size: Annotated[float, Query(gt=0, lt=10.5)],
):
    results = {"item_id": item_id, "size": size}
    if q:
        return {"item_id": item_id, "size": size, "q": q}
    return results


@app.get("/old/{item_id}")
async def read_old(
    *,
    item_id: int = Path(title="The ID of the item to get", ge=1),
    q: str,
):
    return {"item_id": item_id, "q": q}


@app.get("/old-size/{item_id}")
async def read_old_size(
    *,
    item_id: int = Path(title="The ID of the item to get", ge=0, le=1000),
    q: str,
    size: float = Query(gt=0, lt=10.5),
):
    return {"item_id": item_id, "q": q, "size": size}


@app.get("/described/{item_id}")
async def read_described(
    item_id: Annotated[int, Path(title="Item", description="The ID of the item", examples=[1, 2])],
):
    return {"item_id": item_id}


@app.get("/text/{code}")
async def read_text(code: Annotated[str, Path(min_length=2, max_length=4, pattern="^[a-z]+$")]):
    return {"code": code}

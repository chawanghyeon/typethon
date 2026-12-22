from typing import Annotated

from fastapi import Body, FastAPI

app = FastAPI()


@app.put("/items/{item_id}")
async def read_items(
    item_id: int,
    start: Annotated[float | None, Body()] = None,
    flag: Annotated[bool, Body()] = False,
    numbers: Annotated[frozenset[int], Body()] = frozenset(),
):
    return {"item_id": item_id, "start": start, "flag": flag, "count": len(numbers), "sorted": sorted(numbers)}


@app.put("/sets")
async def read_sets(numbers: set[int], other: Annotated[list[int], Body()]):
    return {"numbers": sorted(numbers), "other": other}

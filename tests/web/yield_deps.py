from collections.abc import AsyncIterator, Iterator
from typing import Annotated

from fastapi import Depends, FastAPI, HTTPException

app = FastAPI()

events: list[str] = []


async def get_db() -> AsyncIterator[str]:
    global events
    events.append("open db")
    try:
        yield "db"
    finally:
        events.append("close db")


def get_session(db: Annotated[str, Depends(get_db)]) -> Iterator[str]:
    global events
    events.append("open session")
    try:
        yield f"session of {db}"
    finally:
        events.append("close session")


def get_owner(name: str = "nobody") -> Iterator[str]:
    global events
    if name == "forbidden":
        raise HTTPException(status_code=403, detail="owner forbidden")
    events.append(f"owner {name}")
    yield name
    events.append(f"owner {name} done")


@app.get("/use")
async def use(db: Annotated[str, Depends(get_db)]) -> dict[str, str]:
    global events
    events.append("handler")
    return {"db": db}


@app.get("/nested")
async def nested(session: Annotated[str, Depends(get_session)], db: Annotated[str, Depends(get_db)]) -> dict[str, str]:
    global events
    events.append("nested handler")
    return {"session": session, "db": db}


@app.get("/fail")
async def fail(db: Annotated[str, Depends(get_db)]) -> dict[str, str]:
    global events
    events.append("fail handler")
    raise HTTPException(status_code=418, detail="teapot")


@app.get("/owner")
async def owner(who: Annotated[str, Depends(get_owner)]) -> dict[str, str]:
    global events
    events.append("owner handler")
    return {"owner": who}


@app.get("/invalid")
async def invalid(n: int, db: Annotated[str, Depends(get_db)]) -> dict[str, str]:
    global events
    events.append("invalid handler")
    return {"db": db}


@app.get("/events")
async def seen() -> list[str]:
    return events


@app.delete("/events")
async def clear() -> dict[str, int]:
    global events
    count = len(events)
    events.clear()
    return {"cleared": count}

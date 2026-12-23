from typing import Annotated

from fastapi import Cookie, Depends, FastAPI, Header, HTTPException

app = FastAPI()


class CommonQueryParams:
    def __init__(self, q: str | None = None, skip: int = 0, limit: int = 100) -> None:
        self.q: str | None = q
        self.skip: int = skip
        self.limit: int = limit


def query_extractor(q: str | None = None) -> str | None:
    return q


def query_or_cookie_extractor(
    q: Annotated[str | None, Depends(query_extractor)], last_query: Annotated[str | None, Cookie()] = None
) -> str:
    if not q:
        return last_query or "nothing"
    return q


async def verify_token(x_token: Annotated[str, Header()]) -> None:
    if x_token != "fake-super-secret-token":
        raise HTTPException(status_code=400, detail="X-Token header invalid")


async def verify_key(x_key: Annotated[str, Header()]) -> str:
    if x_key != "fake-super-secret-key":
        raise HTTPException(status_code=400, detail="X-Key header invalid")
    return x_key


def offset(skip: int = 0) -> int:
    return skip * 2


def double_offset(base: Annotated[int, Depends(offset)], extra: int = 1) -> int:
    return base + extra


CommonsDep = Annotated[CommonQueryParams, Depends()]


@app.get("/items/")
async def read_items(commons: CommonsDep) -> dict[str, str]:
    return {"q": commons.q or "none", "skip": str(commons.skip), "limit": str(commons.limit)}


@app.get("/sub/")
async def read_query(query_or_default: Annotated[str, Depends(query_or_cookie_extractor)]) -> dict[str, str]:
    return {"q_or_cookie": query_or_default}


@app.get("/guarded/", dependencies=[Depends(verify_token), Depends(verify_key)])
async def guarded() -> list[dict[str, str]]:
    return [{"item": "Foo"}, {"item": "Bar"}]


@app.get("/key/")
async def read_key(
    key: Annotated[str, Depends(verify_key)], other: Annotated[str, Depends(verify_key)]
) -> dict[str, str]:
    return {"key": key, "other": other}


@app.get("/chain/")
async def chain(
    total: Annotated[int, Depends(double_offset)], again: Annotated[int, Depends(offset, use_cache=False)]
) -> dict[str, int]:
    return {"total": total, "again": again}

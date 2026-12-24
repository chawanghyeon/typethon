from collections.abc import Iterator
from typing import Annotated, Self

from fastapi import APIRouter, Cookie, Depends, FastAPI, Header, HTTPException, Query

from typethon import inout

app = FastAPI()
events: list[str] = []


class FixedContentQueryChecker:
    def __init__(self, fixed_content: str) -> None:
        self.fixed_content: str = fixed_content

    def __call__(self, q: str = "") -> bool:
        if q:
            return self.fixed_content in q
        return False


class TokenChecker:
    def __init__(self, token: str, label: str) -> None:
        self.token: str = token
        self.label: str = label

    async def __call__(self, x_token: Annotated[str, Header()]) -> str:
        if x_token != self.token:
            raise HTTPException(status_code=401, detail=f"{self.label} token invalid")
        return self.label


class Counter:
    def __init__(self) -> None:
        self.hits: int = 0

    def __call__(self: inout[Self], step: Annotated[int, Query(ge=1)] = 1) -> int:
        self.hits += step
        return self.hits


class Pagination:
    def __init__(self, q: str | None = None, skip: int = 0, limit: int = 100) -> None:
        self.q: str | None = q
        self.skip: int = skip
        self.limit: int = limit


checker = FixedContentQueryChecker("bar")
admin = TokenChecker("admin-secret", "admin")
guard = TokenChecker("guard-secret", "guard")
counter = Counter()


def get_session() -> Iterator[str]:
    global events
    events.append("open")
    try:
        yield "session"
    finally:
        events.append("close")


def query_extractor(q: str | None = None) -> str | None:
    return q


def query_or_cookie_extractor(
    q: Annotated[str | None, Depends(query_extractor)], last_query: Annotated[str | None, Cookie()] = None
) -> str:
    if not q:
        return last_query or "nothing"
    return q


router = APIRouter(prefix="/admin", dependencies=[Depends(admin)])


@router.get("/who")
async def who(label: Annotated[str, Depends(admin)]) -> dict[str, str]:
    return {"admin": label}


app.include_router(router)


@app.get("/query-checker/")
async def read_query_check(fixed_content_included: Annotated[bool, Depends(checker)]) -> dict[str, bool]:
    return {"fixed_content_in_query": fixed_content_included}


@app.get("/guarded/", dependencies=[Depends(guard)])
async def guarded() -> dict[str, str]:
    return {"guarded": "yes"}


@app.get("/count/")
async def count(hits: Annotated[int, Depends(counter)]) -> dict[str, int]:
    global counter
    return {"hits": hits}


@app.get("/session/")
async def session(db: Annotated[str, Depends(get_session, scope="function")]) -> dict[str, str]:
    global events
    events.append("handler")
    return {"db": db}


@app.get("/events/")
async def read_events() -> list[str]:
    return events


@app.get("/sub/")
async def sub(value: Annotated[str, Depends(query_or_cookie_extractor)]) -> dict[str, str]:
    return {"q_or_cookie": value}


@app.get("/page/")
async def page(commons: Annotated[Pagination, Depends()]) -> dict[str, int]:
    return {"skip": commons.skip, "limit": commons.limit}

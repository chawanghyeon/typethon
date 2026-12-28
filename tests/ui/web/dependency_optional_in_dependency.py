from typing import Annotated

from fastapi import Cookie, Depends, FastAPI

app = FastAPI()


def query_extractor(q: str | None = None) -> str | None:
    return q


def query_or_cookie_extractor(
    q: Annotated[str, Depends(query_extractor)],
    last_query: Annotated[str | None, Cookie()] = None,
) -> str | None:
    if not q:
        return last_query
    return q


class Pager:
    def __init__(self, start: str = Depends(query_extractor)) -> None:
        self.start = start or "a"


@app.get("/items/")
async def read_query(
    query_or_default: Annotated[str | None, Depends(query_or_cookie_extractor)],
    pager: Annotated[Pager, Depends()],
):
    return {"q_or_cookie": query_or_default, "start": pager.start}

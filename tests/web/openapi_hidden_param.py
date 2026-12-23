from enum import StrEnum
from typing import Annotated

from fastapi import FastAPI, Query

app = FastAPI()


class Kind(StrEnum):
    a = "a"
    b = "b"


@app.get("/kinds")
async def kinds(kind: Annotated[Kind | None, Query(include_in_schema=False)] = None) -> str:
    return "none" if kind is None else kind.value

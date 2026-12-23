from typing import Annotated, Final

from fastapi import Body, FastAPI, Path, Query
from pydantic import BaseModel, Field

LOWEST: Final = -50.0
HIGHEST: Final = LOWEST * -1
MAX_TEXT = 4 + 4
WORD = "[a-z]+"
WORDS: Final = "^" + WORD + "$"
PAGE = 10
ABOUT = "How many"
EXAMPLES = [WORD, "abc"]
LEVELS = "^(low|high)$"

app = FastAPI()


class Reading(BaseModel):
    value: float = Field(ge=LOWEST, le=HIGHEST, title="Value", description=ABOUT)
    text: str = Field(max_length=MAX_TEXT, pattern=WORDS)
    size: int = PAGE


class Stored(BaseModel):
    id: int
    text: str = Field(pattern=WORDS)
    level: str = Field(default="low", pattern=LEVELS)


@app.post("/readings")
async def add(reading: Annotated[Reading, Body(description=ABOUT)]) -> Reading:
    return Reading(value=reading.value / 2, text=reading.text, size=reading.size + 1)


@app.get("/readings/{low}")
async def find(
    low: Annotated[float, Path(ge=LOWEST, le=HIGHEST)],
    limit: Annotated[int, Query(ge=1, le=PAGE * 10, description=ABOUT)] = PAGE,
    text: str = Query(default=WORD, max_length=MAX_TEXT, alias="q", examples=EXAMPLES),
) -> dict[str, str]:
    return {"low": str(low), "limit": str(limit), "text": text}


@app.post("/stored/{item_id}")
async def store(item_id: int, text: Annotated[str, Body(embed=True, pattern=WORDS)], level: str = "low") -> Stored:
    return Stored(id=item_id, text=text, level=level)

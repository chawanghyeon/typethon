from collections.abc import Iterator

from fastapi import FastAPI
from fastapi.responses import StreamingResponse

app = FastAPI()
NAMES: list[str] = ["a", "b"]


def add(name: str) -> None:
    global NAMES
    NAMES.append(name)


@app.get("/names", response_class=StreamingResponse)
def names() -> Iterator[str]:
    for name in NAMES:
        yield name + "\n"


@app.post("/names/{name}")
def more(name: str) -> int:
    add(name)
    return len(NAMES)

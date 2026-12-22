from collections.abc import Iterable, Iterator

from fastapi import FastAPI

app = FastAPI()


def more() -> Iterator[int]:
    yield 2


@app.get("/numbers")
def numbers() -> Iterable[int]:
    got = yield from more()
    yield 1

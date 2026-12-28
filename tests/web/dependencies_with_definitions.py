from collections.abc import Iterator
from typing import Annotated

from fastapi import Depends, FastAPI

app = FastAPI()


def reader(name: str) -> Iterator[str]:
    def label(text: str) -> str:
        return f"<{text}>"

    yield label(text=name)


def writer(size: int) -> Iterator[str]:
    def label(count: int) -> str:
        return "#" * count

    yield label(size)


@app.get("/both")
def both(first: Annotated[str, Depends(reader)], second: Annotated[str, Depends(writer)]) -> list[str]:
    return [first, second]

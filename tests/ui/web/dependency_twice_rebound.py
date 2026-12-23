from typing import Annotated

from fastapi import Depends, FastAPI

app = FastAPI()


class Counter:
    def __init__(self) -> None:
        self.count: int = 0


def counter() -> Counter:
    return Counter()


@app.get("/")
async def read(a: Annotated[Counter, Depends(counter)], b: Annotated[Counter, Depends(counter)]) -> int:
    a.count += 1
    b = Counter()
    return a.count + b.count

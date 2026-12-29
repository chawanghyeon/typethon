from typing import Annotated

from fastapi import Depends, FastAPI, Query

app = FastAPI()


def number(n: int = 3) -> int:
    return n


Number = Annotated[int, Depends(number)]


def repeated(n: Number, text: str, end: str = ".") -> str:
    return text * n + end


def counted(text: Annotated[str, Query()] = "none", *, n: Number) -> str:
    return f"{text}:{n}"


@app.get("/")
def root(n: Number) -> list[str]:
    return [repeated(n, "ab"), repeated(2, "c", "!"), counted("d", n=n)]


@app.get("/solved")
def solved(first: Annotated[str, Depends(repeated)], second: Annotated[str, Depends(counted)]) -> list[str]:
    return [first, second]

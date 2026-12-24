from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI

order: list[str] = []


class Pager:
    def __init__(self, size: int) -> None:
        self.size: int = size

    def __call__(self, page: int = 1) -> str:
        return f"{self.size}x{page}"


class Scale:
    def __init__(self, factor: int) -> None:
        self.factor: int = factor

    def scaled(self, value: int = 1) -> int:
        return value * self.factor


class Label:
    def __init__(self, text: str = "none") -> None:
        self.text: str = text


pager = Pager(10)
scale = Scale(3)


def tick() -> int:
    global order
    order.append("tick")
    return len(order)


def mark_app() -> None:
    global order
    order.append("app")


def mark_include() -> None:
    global order
    order.append("include")


def mark_router() -> None:
    global order
    order.append("router")


def mark_route() -> None:
    global order
    order.append("route")


app = FastAPI(dependencies=[Depends(mark_app)])
router = APIRouter(prefix="/r", dependencies=[Depends(mark_router)])


@router.get("/order", dependencies=[Depends(mark_route)])
async def read_order() -> list[str]:
    return order


app.include_router(router, dependencies=[Depends(mark_include)])


@app.get("/forms")
async def forms(
    a: Annotated[str, Depends(pager)],
    b: Annotated[int, Depends(scale.scaled)],
    c: Annotated[int, Depends(tick)],
    d: Annotated[int, Depends(tick)],
    e: Annotated[int, Depends(tick, use_cache=False)],
    f: Annotated[Label, Depends(Label)],
) -> dict[str, str]:
    return {"a": a, "b": str(b), "c": str(c), "d": str(d), "e": str(e), "f": f.text}

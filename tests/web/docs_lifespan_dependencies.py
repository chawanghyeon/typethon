from collections.abc import Iterator
from typing import Annotated

from fastapi import APIRouter, Depends, FastAPI

prepared: list[int] = [0]
runs: list[int] = [0]


def prepare() -> None:
    global prepared
    prepared[0] += 1


def settings() -> dict[str, str]:
    return {"name": "typethon", "mode": "lifespan"}


ConfigDep = Annotated[dict[str, str], Depends(settings, scope="lifespan")]


def banner(config: ConfigDep) -> str:
    return config["name"] + "!"


def started() -> int:
    global runs
    runs[0] += 1
    return runs[0]


def numbers() -> Iterator[list[int]]:
    yield [3, 1, 2]


StartedDep = Annotated[int, Depends(started, scope="lifespan")]
BannerDep = Annotated[str, Depends(banner, scope="lifespan")]
NumbersDep = Annotated[list[int], Depends(numbers, scope="lifespan")]


def doubled(base: StartedDep) -> int:
    return base * 2


app = FastAPI(dependencies=[Depends(prepare, scope="lifespan")])
router = APIRouter(dependencies=[Depends(prepare, scope="lifespan")])


@router.get("/config")
def read_config(config: ConfigDep) -> dict[str, str]:
    return {"name": config["name"], "mode": config["mode"]}


@router.get("/banner")
def read_banner(text: BannerDep) -> dict[str, str]:
    return {"banner": text}


@router.get("/once", dependencies=[Depends(prepare, scope="lifespan")])
async def read_once(first: StartedDep, second: StartedDep) -> dict[str, int]:
    return {"first": first, "second": second, "started": runs[0], "prepared": prepared[0]}


@router.get("/numbers")
def read_numbers(items: NumbersDep) -> dict[str, int]:
    return {"total": sum(items), "count": len(items)}


@router.get("/doubled")
def read_doubled(value: Annotated[int, Depends(doubled)]) -> dict[str, int]:
    return {"doubled": value}


app.include_router(router)

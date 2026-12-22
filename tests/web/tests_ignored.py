import pytest
from fastapi import FastAPI

app = FastAPI()


@app.get("/")
async def read_main() -> dict[str, str]:
    return {"msg": "Hello World"}


def helper() -> int:
    return 2


@pytest.mark.anyio
async def test_root() -> None:
    assert helper() == 2


def test_helper() -> None:
    assert pytest.approx(helper()) == 2

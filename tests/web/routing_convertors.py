from typing import Annotated
from uuid import UUID

from fastapi import FastAPI, Path

app = FastAPI()


@app.get("/int/{n:int}")
async def plain_int(n: int) -> dict[str, int]:
    return {"n": n}


@app.get("/least/{n:int}")
async def least(n: Annotated[int, Path(ge=10)]) -> dict[str, int]:
    return {"n": n}


@app.get("/text/{n:int}")
async def int_as_text(n: str) -> dict[str, str]:
    return {"n": n}


@app.get("/real/{x:float}")
async def real(x: Annotated[float, Path(le=2)]) -> dict[str, float]:
    return {"x": x}


@app.get("/real-text/{x:float}")
async def real_as_text(x: str) -> dict[str, str]:
    return {"x": x}


@app.get("/id/{uid:uuid}")
async def by_id(uid: UUID) -> dict[str, str]:
    return {"uid": str(uid)}


@app.get("/id-text/{uid:uuid}")
async def id_as_text(uid: str) -> dict[str, str]:
    return {"uid": uid}


@app.get("/names/me")
async def me() -> dict[str, str]:
    return {"name": "the current user"}


@app.get("/names/{name}")
async def named(name: str) -> dict[str, str]:
    return {"name": name}


@app.get("/files/{file_path:path}")
async def files(file_path: str) -> dict[str, str]:
    return {"file_path": file_path}

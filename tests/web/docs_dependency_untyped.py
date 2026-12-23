from typing import Annotated, Any

from fastapi import Depends, FastAPI, Header

app = FastAPI()


def common(q: str | None = None, skip: int = 0) -> dict[str, Any]:
    return {"q": q, "skip": skip}


async def token(x_token: Annotated[str, Header()] = "none") -> str:
    return x_token.upper()


def counter() -> int:
    return 7


def audit() -> None:
    print("audit")


async def session():
    handle = "session-open"
    yield handle
    print("session-closed")


@app.get("/common/")
async def read_common(params: Annotated[dict, Depends(common)]):
    return params


@app.get("/token/")
async def read_token(value: Annotated[str, Depends(token)]):
    return {"token": value}


@app.get("/counter/", dependencies=[Depends(audit)])
async def read_counter(n: Annotated[int, Depends(counter)]):
    return {"n": n + 1}


@app.get("/session/")
async def read_session(handle: Annotated[str, Depends(session)]):
    return {"handle": handle}

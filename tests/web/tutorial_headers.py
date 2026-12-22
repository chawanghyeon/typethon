from typing import Annotated, Union

from fastapi import FastAPI, Header

app = FastAPI()


@app.get("/items/")
async def read_items(user_agent: Annotated[str | None, Header()] = None):
    return {"User-Agent": user_agent}


@app.get("/old-items/")
async def read_old_items(user_agent: Union[str, None] = Header(default=None)):
    return {"User-Agent": user_agent}


@app.get("/strange/")
async def read_strange(strange_header: Annotated[str | None, Header(convert_underscores=False)] = None):
    return {"strange_header": strange_header}


@app.get("/duplicates/")
async def read_duplicates(x_token: Annotated[list[str] | None, Header()] = None):
    return {"X-Token values": x_token}


@app.get("/old-duplicates/")
async def read_old_duplicates(x_token: Union[list[str], None] = Header(default=None)):
    return {"X-Token values": x_token}


@app.get("/required/")
async def read_required(x_token: Annotated[str, Header()], x_count: Annotated[int, Header(ge=1)] = 1):
    return {"x_token": x_token, "x_count": x_count}


@app.get("/aliased/")
async def read_aliased(token: Annotated[str | None, Header(alias="X-Real-Token", description="Real token")] = None):
    return {"token": token}

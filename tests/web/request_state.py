from typing import Annotated

from fastapi import Depends, FastAPI, Header, Request

from typethon import inout, own


class Visitor:
    def __init__(self, name: str, visits: own[list[str]]) -> None:
        self.name: str = name
        self.visits: list[str] = visits


async def identify(request: inout[Request], x_user: Annotated[str, Header()]) -> None:
    request.state.user = x_user
    request.state.visitor = Visitor(x_user, [x_user, "seen"])
    request.state.count: int = 1


async def bump(request: inout[Request]) -> int:
    request.state.count += 1
    return request.state.count


app = FastAPI()


@app.get("/me", dependencies=[Depends(identify)])
async def me(request: Request, counted: Annotated[int, Depends(bump)]) -> dict[str, str]:
    return {
        "user": request.state.user,
        "visitor": request.state.visitor.name,
        "visits": ",".join(request.state.visitor.visits),
        "count": str(request.state.count),
        "counted": str(counted),
    }


@app.get("/anonymous")
async def anonymous(request: Request) -> dict[str, str]:
    return {"user": request.state.user}

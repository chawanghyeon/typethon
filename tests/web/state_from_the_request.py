import time
from collections.abc import Awaitable, Callable

from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse

app = FastAPI()


@app.middleware("http")
async def trace(request: Request, call_next: Callable[[Request], Awaitable[Response]]) -> Response:
    request.state.trace = request.headers.get("x-trace", f"req-{len(request.url.path):04d}")
    request.state.who = request.cookies.get("who")
    request.state.how = request.method
    request.state.began = time.perf_counter()
    response = await call_next(request)
    response.headers.update({"X-Trace": request.state.trace, "x-late": "1"})
    print(response.headers.setdefault("X-Late", "2"), response.headers.setdefault("X-New", "3"))
    return response


@app.get("/a")
async def a(request: Request, response: Response) -> dict[str, str | None]:
    response.headers["x-late"] = "0"
    response.headers.update({"ETag": "q", "Location": f"/a/{1}"})
    return {"trace": request.state.trace, "who": request.state.who, "how": request.state.how}


@app.get("/b")
async def b() -> JSONResponse:
    made = JSONResponse({"a": 1})
    made.headers.update({"content-type": "text/x"})
    return made

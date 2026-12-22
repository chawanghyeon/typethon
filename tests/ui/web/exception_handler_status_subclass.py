from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import PlainTextResponse

app = FastAPI()


class Teapot(HTTPException):
    pass


async def not_found(request: Request, exc: HTTPException) -> PlainTextResponse:
    return PlainTextResponse("missing", status_code=404)


async def teapot(request: Request, exc: Teapot) -> PlainTextResponse:
    return PlainTextResponse("teapot", status_code=418)


app.add_exception_handler(404, not_found)
app.add_exception_handler(Teapot, teapot)


@app.get("/")
async def root() -> dict[str, str]:
    raise Teapot(status_code=418)

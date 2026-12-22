from fastapi import FastAPI, Response
from fastapi.middleware.gzip import GZipMiddleware
from fastapi.responses import PlainTextResponse

app = FastAPI()
app.add_middleware(GZipMiddleware, minimum_size=10, compresslevel=1, exclude_content_types=("text/csv", "audio/*"))


def rows(count: int) -> str:
    return "".join([f"{i},name {i},value {i * 7}\n" for i in range(count)])


@app.get("/text")
async def text() -> PlainTextResponse:
    return PlainTextResponse(rows(40))


@app.get("/csv")
async def csv() -> Response:
    return Response(rows(40), media_type="text/csv")


@app.get("/csv-charset")
async def csv_charset() -> Response:
    return Response(rows(40), media_type="text/csv; charset=utf-8")


@app.get("/audio")
async def audio() -> Response:
    return Response(rows(40), media_type="audio/mpeg")


@app.get("/tiny")
async def tiny() -> PlainTextResponse:
    return PlainTextResponse("abc")


@app.get("/json")
async def data() -> dict[str, list[int]]:
    return {"values": [i for i in range(100)]}

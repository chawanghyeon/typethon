from fastapi import FastAPI, Response
from fastapi.responses import HTMLResponse, JSONResponse, PlainTextResponse, RedirectResponse

app = FastAPI()


@app.get("/html", response_class=HTMLResponse)
async def html() -> str:
    return "<html><body><h1>Hello 한글</h1></body></html>"


@app.get("/text", response_class=PlainTextResponse)
async def text() -> str:
    return "plain text\nwith lines"


@app.get("/xml")
async def xml() -> Response:
    return Response(content="<data>한글</data>", media_type="application/xml")


@app.get("/bytes")
async def raw() -> Response:
    return Response(content=b"\x00\x01\xff", media_type="application/octet-stream")


@app.get("/json-direct")
async def json_direct() -> JSONResponse:
    return JSONResponse(content={"a": 1}, status_code=202, headers={"X-Thing": "1"})


@app.get("/redirect-class", response_class=RedirectResponse)
async def redirect_class() -> str:
    return "/text"


@app.get("/unicode")
async def unicode() -> JSONResponse:
    return JSONResponse({"msg": '한글 ✓ \u00e9 " \\ /', "emoji": "😀", "control": "\u0001\u001f\u007f"})


@app.get("/numbers")
async def numbers() -> JSONResponse:
    return JSONResponse({"i": 1, "f": 1.0, "big": 12345678901234567890, "small": 1e-7, "huge": 1e22, "neg": -0.0})


@app.get("/empty")
async def empty() -> Response:
    return Response()


@app.get("/with-headers")
async def with_headers(response: Response) -> dict[str, str]:
    response.headers["X-First"] = "1"
    response.headers["X-Second"] = "한"
    response.media_type = "application/vnd.test+json"
    return {"ok": "yes"}


@app.get("/media-type")
async def media_type() -> Response:
    return Response(content="x", media_type="text/csv", headers={"content-disposition": "attachment; filename=a.csv"})


@app.get("/charset")
async def charset() -> Response:
    return Response(content="한글", media_type="text/plain; charset=utf-8")

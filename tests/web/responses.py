from fastapi import FastAPI, Response, status
from fastapi.responses import HTMLResponse, PlainTextResponse, RedirectResponse
from pydantic import BaseModel


class Profile(BaseModel):
    name: str
    nickname: str | None = None


app = FastAPI()


@app.get("/text", response_class=PlainTextResponse)
async def text() -> str:
    return "hello"


@app.get("/html", response_class=HTMLResponse)
async def page() -> str:
    return "<p>hi</p>"


@app.delete("/gone", status_code=204)
async def gone() -> None:
    return None


@app.post("/made", status_code=status.HTTP_201_CREATED)
async def made() -> dict[str, str]:
    return {"made": "yes"}


@app.get("/redirect")
async def redirect() -> RedirectResponse:
    return RedirectResponse(url="/text")


@app.get("/profile", response_model_exclude_none=True)
async def profile() -> Profile:
    return Profile(name="ann", nickname=None)


@app.get("/plain")
async def plain() -> Response:
    return Response(content="raw", status_code=202, media_type="text/plain")

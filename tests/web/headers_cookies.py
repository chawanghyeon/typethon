from typing import Annotated

from fastapi import Cookie, FastAPI, Header, HTTPException, Response
from pydantic import BaseModel

app = FastAPI()


class Seen(BaseModel):
    user_agent: str | None = None
    x_token: list[str] = []
    strange_header: str | None = None


@app.get("/headers")
async def read_headers(
    user_agent: Annotated[str | None, Header()] = None,
    x_token: Annotated[list[str] | None, Header()] = None,
    strange_header: Annotated[str | None, Header(convert_underscores=False)] = None,
) -> Seen:
    return Seen(user_agent=user_agent, x_token=x_token or [], strange_header=strange_header)


@app.get("/required-header")
async def required_header(x_key: Annotated[str, Header()], x_count: Annotated[int, Header()]) -> dict[str, str]:
    return {"x_key": x_key, "x_count": str(x_count)}


@app.get("/cookies")
async def read_cookie(
    ads_id: Annotated[str | None, Cookie()] = None, session: Annotated[int, Cookie()] = 0
) -> dict[str, str]:
    return {"ads_id": ads_id or "none", "session": str(session)}


@app.post("/login")
async def login(response: Response) -> dict[str, str]:
    response.set_cookie(key="session", value="abc123", httponly=True, max_age=3600, path="/", samesite="lax")
    response.set_cookie(key="theme", value="dark mode; ok")
    response.headers["X-Custom"] = "yes"
    return {"message": "ok"}


@app.post("/logout")
async def logout(response: Response) -> dict[str, str]:
    response.delete_cookie("session")
    response.headers.append("X-Custom", "one")
    response.headers.append("X-Custom", "two")
    return {"message": "bye"}


@app.post("/late")
async def late(response: Response, after: int) -> dict[str, str]:
    try:
        response.set_cookie("late", "x", expires=after)
    except OverflowError as e:
        return {"overflow": str(e)}
    except OSError as e:
        return {"system": str(e)}
    return {"message": "set"}


@app.post("/cookie")
async def cookie(response: Response, key: str, value: str = "x", path: str = "/", domain: str = "") -> dict[str, str]:
    try:
        response.set_cookie(key, value, path=path, domain=domain)
    except Exception as e:
        return {"refused": str(e)}
    return {"message": "set"}


@app.get("/same-site")
async def same_site(response: Response, given: str) -> dict[str, str]:
    try:
        response.set_cookie("a", "b", expires="", samesite=given)
    except AssertionError as e:
        return {"refused": str(e)}
    return {"message": "set"}


@app.get("/named")
async def named(name: str) -> dict[str, str]:
    raise HTTPException(status_code=404, detail="gone", headers={name: "v"})

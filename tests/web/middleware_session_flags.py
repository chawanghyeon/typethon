from fastapi import FastAPI, Request
from starlette.middleware.sessions import SessionMiddleware

from typethon import inout

SECRET = "another-secret"

app = FastAPI()
app.add_middleware(
    SessionMiddleware,
    secret_key=SECRET,
    session_cookie="sid",
    max_age=None,
    path="/app",
    same_site="none",
    https_only=True,
    domain="example.com",
    partitioned=True,
)


@app.get("/app/set/{token}")
async def set_token(token: str, request: inout[Request]) -> dict[str, str]:
    request.session["token"] = token
    return {"set": token}


@app.get("/app/get")
async def get_token(request: Request) -> dict[str, str]:
    token: str = request.session.get("token", "")
    return {"token": token}


@app.get("/app/out")
async def out(request: inout[Request]) -> dict[str, str]:
    request.session.clear()
    return {"out": "yes"}

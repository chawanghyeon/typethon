from typing import Any

from fastapi import FastAPI, Request
from starlette.middleware.sessions import SessionMiddleware

from typethon import inout

app = FastAPI()
app.add_middleware(SessionMiddleware, secret_key="session-test-secret", max_age=3600, same_site="strict")


@app.get("/whoami")
async def whoami(request: Request) -> dict[str, str]:
    name: str = request.session.get("name", "nobody")
    return {"name": name}


@app.get("/noop")
async def noop(request: Request) -> dict[str, str]:
    return {"read": str(request.session.get("name", "none"))}


@app.get("/login/{name}")
async def login(name: str, request: inout[Request]) -> dict[str, str]:
    request.session["name"] = name
    request.session["roles"] = ["reader", "writer"]
    return {"logged_in": name}


@app.get("/read")
async def read(request: Request) -> dict[str, Any]:
    return {
        "name": request.session.get("name"),
        "roles": request.session.get("roles"),
        "size": len(request.session),
    }


@app.get("/count")
async def count(request: inout[Request]) -> dict[str, int]:
    seen: int = request.session.get("count", 0)
    request.session["count"] = seen + 1
    return {"count": seen + 1}


@app.get("/has/{key}")
async def has(key: str, request: Request) -> dict[str, bool]:
    return {"has": key in request.session}


@app.get("/update")
async def update(request: inout[Request]) -> dict[str, int]:
    request.session.update({"a": 1, "b": "two"})
    return {"size": len(request.session)}


@app.get("/pop/{key}")
async def pop(key: str, request: inout[Request]) -> dict[str, Any]:
    gone: Any = request.session.pop(key, None)
    return {"popped": gone}


@app.get("/drop/{key}")
async def drop(key: str, request: inout[Request]) -> dict[str, bool]:
    present = key in request.session
    if present:
        del request.session[key]
    return {"dropped": present}


@app.get("/clear")
async def clear(request: inout[Request]) -> dict[str, str]:
    request.session.clear()
    return {"cleared": "yes"}

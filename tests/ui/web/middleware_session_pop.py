from fastapi import FastAPI, Request
from starlette.middleware.sessions import SessionMiddleware

app = FastAPI()
app.add_middleware(SessionMiddleware, secret_key="secret")


@app.get("/")
async def root(request: Request) -> dict[str, str]:
    request.session.pop("user")
    return {"a": "b"}

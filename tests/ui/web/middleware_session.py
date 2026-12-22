from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

app = FastAPI()
app.add_middleware(SessionMiddleware, secret_key="secret")


@app.get("/")
async def root() -> dict[str, str]:
    return {"a": "b"}

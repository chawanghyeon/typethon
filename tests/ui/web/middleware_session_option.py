from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

app = FastAPI()
app.add_middleware(SessionMiddleware, secret_key="secret", max_age="soon")


@app.get("/")
async def root() -> dict[str, str]:
    return {"a": "b"}

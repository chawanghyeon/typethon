from fastapi import FastAPI
from starlette.middleware.sessions import SessionMiddleware

app = FastAPI()
app.add_middleware(SessionMiddleware, session_cookie="sid")


@app.get("/")
async def root() -> dict[str, str]:
    return {"a": "b"}

from fastapi import FastAPI, Request, Response
from starlette.middleware.base import BaseHTTPMiddleware

app = FastAPI()


class Count(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next) -> Response:
        self.seen.append(request.method)
        return await call_next(request)


app.add_middleware(Count)


@app.get("/")
async def root() -> dict[str, str]:
    return {"a": "b"}

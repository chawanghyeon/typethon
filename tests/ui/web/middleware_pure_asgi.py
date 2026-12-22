from fastapi import FastAPI

app = FastAPI()


class Timing:
    def __init__(self, app: FastAPI) -> None:
        self.app = app

    async def __call__(self, scope: dict[str, str], receive: str, send: str) -> None:
        await self.app(scope, receive, send)


app.add_middleware(Timing)


@app.get("/")
async def root() -> dict[str, str]:
    return {"a": "b"}

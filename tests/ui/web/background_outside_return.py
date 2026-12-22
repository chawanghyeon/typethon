from fastapi import FastAPI
from fastapi.responses import PlainTextResponse
from starlette.background import BackgroundTask

app = FastAPI()


def record(text: str) -> None:
    print(text)


@app.get("/")
async def root() -> PlainTextResponse:
    made = PlainTextResponse("b", background=BackgroundTask(record, "b"))
    return made

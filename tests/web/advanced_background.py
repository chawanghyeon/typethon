from typing import Annotated

from fastapi import BackgroundTasks, Depends, FastAPI, Request

app = FastAPI()

log: list[str] = []


def write_log(message: str) -> None:
    global log
    log.append(f"log: {message}")


def get_query(background_tasks: BackgroundTasks, q: str | None = None) -> str | None:
    if q:
        message = f"found query: {q}\n"
        background_tasks.add_task(write_log, message)
    return q


@app.post("/send-notification/{email}")
async def send_notification(
    email: str, background_tasks: BackgroundTasks, q: Annotated[str | None, Depends(get_query)]
) -> dict[str, str]:
    message = f"message to {email}\n"
    background_tasks.add_task(write_log, message)
    return {"message": "Message sent"}


@app.get("/request-info/{name}")
async def request_info(name: str, request: Request) -> dict[str, str]:
    return {
        "method": request.method,
        "path": request.url.path,
        "query": request.url.query,
        "agent": request.headers.get("user-agent", "none"),
        "name": request.path_params["name"],
        "flag": request.query_params.get("flag", "unset"),
        "session": request.cookies.get("session", "none"),
    }


@app.post("/request-body/")
async def request_body(request: Request) -> dict[str, int]:
    body = await request.body()
    return {"length": len(body)}


@app.get("/log")
async def read_log() -> list[str]:
    return log

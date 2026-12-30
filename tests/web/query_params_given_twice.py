from typing import Any
from urllib.parse import urlencode

from fastapi import APIRouter, FastAPI, Request, WebSocket

app = FastAPI()
router = APIRouter()


def next_link(request: Request, after: int) -> str:
    pairs = [(k, v) for k, v in request.query_params.multi_items() if k != "after"]
    return f"{request.url.path}?{urlencode([*pairs, ('after', str(after))])}"


@app.get("/items")
def items(request: Request) -> dict[str, Any]:
    return {
        "next": next_link(request, 7),
        "tags": request.query_params.getlist("tag"),
        "none": request.query_params.getlist("no"),
        "count": len(request.query_params.multi_items()),
        "last": request.query_params.get("tag"),
    }


@router.websocket("/ws")
async def ws(socket: WebSocket) -> None:
    await socket.accept()
    for name, value in socket.query_params.multi_items():
        await socket.send_text(f"{name}={value}")
    await socket.send_text(",".join(socket.query_params.getlist("a")))
    await socket.close()


app.include_router(router)

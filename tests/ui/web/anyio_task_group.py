import anyio
from fastapi import FastAPI

app = FastAPI()


@app.get("/")
async def read() -> dict[str, int]:
    async with anyio.create_task_group() as group:
        group.cancel_scope.cancel()
    return {"ok": 1}

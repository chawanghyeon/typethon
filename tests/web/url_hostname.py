from fastapi import FastAPI, Request

app = FastAPI()


@app.get("/host")
async def read(request: Request) -> dict[str, str | None]:
    return {"host": request.url.hostname}

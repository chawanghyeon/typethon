from fastapi import FastAPI, Request

app = FastAPI()


@app.get("/")
async def read(request: Request) -> dict[str, str]:
    return {"client": str(request.scope["client"])}

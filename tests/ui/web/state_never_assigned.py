from fastapi import FastAPI, Request

app = FastAPI()


@app.get("/")
async def read(request: Request) -> dict[str, str]:
    return {"name": request.app.state.name}

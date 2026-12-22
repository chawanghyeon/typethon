from fastapi import FastAPI, Request

app = FastAPI()
app.state.name: str = "app"


@app.delete("/")
async def remove(request: Request) -> dict[str, str]:
    del request.app.state.name
    return {"deleted": "name"}

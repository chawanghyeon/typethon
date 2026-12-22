from fastapi import FastAPI, Request

app = FastAPI()
app.state.items = []


@app.get("/")
async def read(request: Request) -> dict[str, int]:
    return {"count": len(request.app.state.items)}

from fastapi import FastAPI
from fastapi.responses import JSONResponse

app = FastAPI()


@app.get("/portal")
async def get_portal(teleport: bool = False) -> JSONResponse | dict:
    if teleport:
        return JSONResponse(content={"message": "Here's your interdimensional portal."})
    return {"message": "Hello World"}


@app.post("/portal", tags=["portal"], status_code=201)
async def make_portal(teleport: bool = False) -> JSONResponse | dict[str, str]:
    if teleport:
        return JSONResponse(content={"message": "moved"})
    return {"message": "made"}


@app.get("/model", response_model=dict[str, str])
async def get_model(teleport: bool = False) -> JSONResponse | dict[str, str]:
    if teleport:
        return JSONResponse(content={"message": "moved"})
    return {"message": "made"}

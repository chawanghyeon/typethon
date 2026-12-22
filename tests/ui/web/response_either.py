from fastapi import FastAPI
from fastapi.responses import JSONResponse

app = FastAPI()


@app.get("/portal")
async def get_portal(teleport: bool = False) -> JSONResponse | dict:
    if teleport:
        return JSONResponse(content={"message": "Here's your interdimensional portal."})
    return {"message": "Hello World"}

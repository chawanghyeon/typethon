from fastapi import FastAPI, HTTPException
from fastapi.responses import FileResponse

app = FastAPI()


@app.get("/image/{name}")
async def image(name: str) -> FileResponse:
    if not name.endswith(".png"):
        raise HTTPException(status_code=404)
    return FileResponse("tests/web/data/" + name)


@app.get("/note/{name}")
async def note(name: str) -> FileResponse:
    return FileResponse("tests/web/data/" + name, media_type="text/plain")

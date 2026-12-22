from fastapi import FastAPI
from fastapi.responses import FileResponse

app = FastAPI()


def page() -> FileResponse:
    return FileResponse("page.html")


@app.get("/")
async def root() -> FileResponse:
    return page()

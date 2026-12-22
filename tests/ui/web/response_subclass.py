from fastapi import FastAPI, Response

app = FastAPI()


class PNGResponse(Response):
    media_type = "image/png"


@app.get("/", response_class=PNGResponse)
async def root() -> bytes:
    return b"png"

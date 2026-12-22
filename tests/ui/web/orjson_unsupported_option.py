from typing import Any

import orjson
from fastapi import FastAPI, Response

app = FastAPI()


class UtcResponse(Response):
    media_type = "application/json"

    def render(self, content: Any) -> bytes:  # noqa: ANN401
        return orjson.dumps(content, option=orjson.OPT_UTC_Z)


@app.get("/", response_class=UtcResponse)
async def main() -> dict[str, str]:
    return {"message": "Hello World"}

from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


class Plain(BaseModel):
    data: bytes


class Holder(BaseModel):
    model_config = {"val_json_bytes": "base64", "ser_json_bytes": "base64"}

    plain: Plain
    chunks: list[bytes]
    first: bytes | None = None


@app.post("/plain")
def post_plain(body: Plain) -> Plain:
    return body


@app.post("/holder")
def post_holder(body: Holder) -> Holder:
    return body


@app.post("/sizes")
def post_sizes(body: Holder) -> dict[str, int | list[int]]:
    return {"plain": len(body.plain.data), "chunks": [len(c) for c in body.chunks]}

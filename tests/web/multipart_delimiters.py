from typing import Annotated

from fastapi import FastAPI, File, Form

app = FastAPI()


@app.post("/files/")
def files(file: Annotated[bytes, File()]) -> dict[str, int]:
    return {"size": len(file)}


@app.post("/two/")
def two(a: Annotated[str, Form()] = "none", b: Annotated[str, Form()] = "none") -> dict[str, str]:
    return {"a": a, "b": b}

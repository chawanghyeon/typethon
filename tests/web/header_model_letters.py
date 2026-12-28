from typing import Annotated

from fastapi import FastAPI, Header
from pydantic import BaseModel, ConfigDict

app = FastAPI()


class Trace(BaseModel):
    model_config = ConfigDict(extra="forbid")

    host: str
    accept_encoding: str = ""
    X_Trace: str = "none"


@app.get("/trace")
async def read_trace(trace: Annotated[Trace, Header()]) -> dict[str, str]:
    return {"trace": trace.X_Trace}

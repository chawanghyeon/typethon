from fastapi import FastAPI
from pydantic import AwareDatetime, BaseModel, NaiveDatetime

app = FastAPI()


class Slot(BaseModel):
    start: AwareDatetime


@app.get("/at")
def at(when: AwareDatetime, local: NaiveDatetime | None = None) -> dict[str, str]:
    return {"when": when.isoformat(), "local": str(local)}


@app.post("/slots")
def add(slot: Slot) -> Slot:
    return slot

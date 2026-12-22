from fastapi import FastAPI
from pydantic import BaseModel

app = FastAPI()


class Note(BaseModel):
    title: str
    body: str
    tags: list[str] = []


@app.post("/notes/")
async def create_note(note: Note) -> Note:
    return note


@app.get("/paths/{name}")
async def read_path(name: str, q: str = "") -> dict[str, str]:
    return {"name": name, "q": q}

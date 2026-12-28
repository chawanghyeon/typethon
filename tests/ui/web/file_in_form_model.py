from typing import Annotated

from fastapi import FastAPI, Form, UploadFile
from pydantic import BaseModel

app = FastAPI()


class Sheet(BaseModel):
    title: str
    pages: list[int] = []
    cover: UploadFile


@app.post("/sheets")
async def add_sheet(sheet: Annotated[Sheet, Form()]) -> dict[str, str | int | None]:
    data = await sheet.cover.read()
    return {"title": sheet.title, "pages": sum(sheet.pages), "file": sheet.cover.filename, "text": data.decode()}

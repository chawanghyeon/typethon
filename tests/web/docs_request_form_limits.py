from typing import Annotated

from fastapi import FastAPI, File, Form, UploadFile

app = FastAPI(form_limits={"max_fields": 2, "max_part_size": 1024})


@app.post("/notes")
async def create_note(text: Annotated[str, Form()]):
    return {"size": len(text)}


@app.post("/documents", form_limits={"max_part_size": 4096})
async def create_document(text: Annotated[str, Form()]):
    return {"size": len(text)}


@app.post("/files", form_limits={"max_files": 1})
async def create_files(files: Annotated[list[UploadFile], File()]):
    return {"names": [f.filename for f in files]}

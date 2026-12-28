from typing import Annotated

from fastapi import Depends, FastAPI, File, UploadFile

from typethon import inout

app = FastAPI()


async def first_line(file: inout[UploadFile]) -> str:
    head = await file.read(4)
    return head.decode()


async def whole(file: inout[UploadFile]) -> str:
    data = await file.read()
    return data.decode()


async def first_letters(files: inout[Annotated[list[UploadFile], File()]]) -> str:
    found = ""
    for file in files:
        part = await file.read(1)
        found += part.decode()
    return found


@app.post("/rest")
async def rest(file: UploadFile, head: Annotated[str, Depends(first_line)]) -> dict[str, str]:
    data = await file.read()
    return {"head": head, "rest": data.decode()}


@app.post("/again")
async def again(file: UploadFile, text: Annotated[str, Depends(whole)]) -> dict[str, str]:
    data = await file.read()
    await file.seek(0)
    more = await file.read()
    return {"text": text, "left": data.decode(), "after seek": more.decode()}


@app.post("/many")
async def many(files: list[UploadFile], letters: Annotated[str, Depends(first_letters)]) -> list[str]:
    found = [letters]
    for file in files:
        data = await file.read()
        found.append(data.decode())
    return found

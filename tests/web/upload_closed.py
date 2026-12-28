from fastapi import FastAPI, UploadFile

app = FastAPI()


@app.post("/closed")
async def closed(file: UploadFile) -> dict[str, str]:
    first = await file.read(2)
    await file.close()
    await file.close()
    try:
        rest = await file.read()
    except ValueError as e:
        return {"first": first.decode(), "error": str(e), "name": file.filename or "", "size": str(file.size)}
    return {"first": first.decode(), "rest": rest.decode()}


@app.post("/moved")
async def moved(files: list[UploadFile]) -> list[str]:
    seen: list[str] = []
    for file in files:
        await file.close()
        try:
            await file.seek(0)
        except ValueError as e:
            seen.append(str(e))
    return seen

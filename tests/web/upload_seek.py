from fastapi import FastAPI, UploadFile

app = FastAPI()


@app.post("/tail")
async def tail(file: UploadFile, at: int = 0) -> dict[str, str]:
    try:
        await file.seek(at)
    except ValueError as e:
        return {"error": str(e)}
    data = await file.read()
    return {"data": data.decode()}

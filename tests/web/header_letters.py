from fastapi import FastAPI, HTTPException, Response

app = FastAPI()


@app.get("/raised")
async def raised() -> dict[str, str]:
    raise HTTPException(status_code=400, detail="no", headers={"X-Name": "\uac00"})


@app.get("/raised-name")
async def raised_name() -> dict[str, str]:
    raise HTTPException(status_code=400, detail="no", headers={"X-\uac00": "a"})


@app.get("/latin")
async def latin(response: Response) -> dict[str, str]:
    response.set_cookie("a", "caf\u00e9 \x7f"[:5])
    raise HTTPException(status_code=404, detail="no", headers={"X-Name": "caf\u00e9"})


@app.get("/cookie")
async def cookie(response: Response) -> dict[str, str]:
    try:
        response.set_cookie("a", "\uac00")
    except UnicodeEncodeError as e:
        return {"text": str(e)}
    return {"text": "set"}


@app.get("/samesite")
async def samesite(response: Response) -> dict[str, str]:
    try:
        response.set_cookie("path", "\uac00")
    except UnicodeEncodeError:
        return {"text": "encode"}
    except Exception as e:
        return {"text": str(e)}
    return {"text": "set"}

from fastapi import FastAPI, HTTPException, Request
from fastapi.responses import JSONResponse

app = FastAPI()


@app.exception_handler(HTTPException)
async def failed(request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(
        {"code": exc.status_code, "error": exc.detail, "text": f"{exc.detail}"}, status_code=exc.status_code
    )


async def refuse(kind: str) -> str:
    if kind == "dict":
        raise HTTPException(status_code=409, detail={"reason": "taken", "by": [1, 2]})
    if kind == "list":
        raise HTTPException(status_code=400, detail=["a", None, True])
    if kind == "number":
        raise HTTPException(status_code=400, detail=7)
    if kind == "text":
        raise HTTPException(status_code=400, detail="plain")
    raise HTTPException(status_code=404)


@app.get("/fail/{kind}")
async def fail(kind: str) -> str:
    return await refuse(kind)


@app.get("/again/{kind}")
async def again(kind: str) -> str:
    try:
        return await refuse(kind)
    except HTTPException as exc:
        raise HTTPException(status_code=418, detail={"first": exc.detail}) from exc

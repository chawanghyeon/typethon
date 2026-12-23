from fastapi import FastAPI, HTTPException, Response
from fastapi.responses import JSONResponse

app = FastAPI()


@app.get("/both")
def both() -> Response:
    return Response(content=b"hello", headers={"transfer-encoding": "chunked"})


@app.get("/problem")
def problem() -> None:
    raise HTTPException(status_code=400, detail="bad", headers={"content-type": "application/problem+json"})


@app.get("/vendor")
def vendor() -> JSONResponse:
    return JSONResponse({"a": 1}, headers={"Content-Type": "application/vnd.api+json"})


@app.get("/closing")
def closing(response: Response) -> dict[str, bool]:
    response.headers["connection"] = "keep-alive, close"
    return {"ok": True}

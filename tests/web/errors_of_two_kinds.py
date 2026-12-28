from fastapi import FastAPI, Request
from fastapi.responses import JSONResponse

app = FastAPI()


class ShopError(Exception):
    def __init__(self, message: str) -> None:
        super().__init__(message)
        self.message: str = message


class Unknown(ShopError, FileNotFoundError):
    pass


class Rare(Unknown):
    pass


@app.exception_handler(FileNotFoundError)
async def file_missing(request: Request, exc: FileNotFoundError) -> JSONResponse:
    return JSONResponse(status_code=404, content={"file": str(exc)})


@app.exception_handler(ShopError)
async def shop_failed(request: Request, exc: ShopError) -> JSONResponse:
    return JSONResponse(status_code=409, content={"shop": exc.message})


@app.get("/fail/{kind}")
async def fail(kind: str) -> dict[str, str]:
    if kind == "unknown":
        raise Unknown("no such apple")
    if kind == "rare":
        raise Rare("no such pear")
    if kind == "shop":
        raise ShopError("closed")
    if kind == "file":
        raise FileNotFoundError("a.txt")
    return {"kind": kind}

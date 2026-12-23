from fastapi import FastAPI, HTTPException
from starlette.exceptions import HTTPException as StarletteHTTPException

app = FastAPI()


@app.get("/items/{n}")
async def read(n: int) -> dict[str, str]:
    try:
        if n == 0:
            raise StarletteHTTPException(status_code=404)
        raise HTTPException(status_code=409)
    except HTTPException as exc:
        return {"fastapi": str(exc.detail)}
    except Exception:
        return {"other": "error"}

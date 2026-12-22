from fastapi import Depends, FastAPI


def count(limit: int = 1) -> int:
    return limit


app = FastAPI(dependencies=[Depends(count, scope="lifespan")])


@app.get("/")
def read() -> dict[str, str]:
    return {"ok": "yes"}

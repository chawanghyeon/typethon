from fastapi import Depends, FastAPI


def prepare() -> None:
    return


app = FastAPI(dependencies=[Depends(prepare, scope="lifespan", use_cache=False)])


@app.get("/")
def read() -> dict[str, str]:
    return {"ok": "yes"}

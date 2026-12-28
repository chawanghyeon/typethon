import tinypkg
from fastapi import FastAPI

app = FastAPI()


@app.get("/version")
def read_version() -> dict[str, str]:
    return {"version": tinypkg.VERSION}

import uvicorn
from fastapi import FastAPI

app = FastAPI(title="shop", telemetry=True)


@app.get("/")
def root(n: int) -> dict[str, int]:
    return {"n": n + "1"}


def start() -> None:
    uvicorn.run(
        app,
        workers=4,
    )


if __name__ == "__main__":
    print("starting")
    start()

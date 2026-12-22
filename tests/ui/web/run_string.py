import uvicorn
from fastapi import FastAPI

app = FastAPI()


@app.get("/")
async def root() -> dict[str, str]:
    return {"hello": "world"}


if __name__ == "__main__":
    uvicorn.run("web_run_string:app", port=8000)

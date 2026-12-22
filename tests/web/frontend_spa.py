from fastapi import FastAPI

app = FastAPI()


@app.get("/api/items")
async def items() -> list[str]:
    return ["a", "b"]


app.frontend("/", directory="tests/web/data/spa", fallback="index.html")

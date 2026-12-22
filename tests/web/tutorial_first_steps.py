from fastapi import FastAPI

app = FastAPI()


@app.get("/")
async def root():
    return {"message": "Hello World"}


@app.get("/sync")
def sync_root():
    return {"message": "Hello Sync"}


@app.get("/typed")
async def typed() -> dict[str, str]:
    return {"message": "Hello Typed"}


@app.get("/numbers")
async def numbers():
    return {"ints": [1, 2, 3], "nested": {"ok": True, "nothing": None}, "float": 1.5}


@app.get("/items/")
async def items_list():
    return [{"id": 1}, {"id": 2}]


@app.get("/plain-text")
async def plain_text():
    return "just text"


@app.get("/nothing")
async def nothing():
    return None


@app.get("/no-return")
async def no_return():
    pass

from fastapi import FastAPI

app = FastAPI()

items: dict[str, str] = {}


@app.on_event("startup")
async def startup_event() -> None:
    global items
    items["foo"] = "Fighters"
    items["bar"] = "Tenders"


@app.on_event("startup")
def second_startup() -> None:
    global items
    items["baz"] = "second"


@app.on_event("shutdown")
def shutdown_event() -> None:
    global items
    items.clear()


@app.get("/items/{item_id}")
async def read_items(item_id: str) -> dict[str, str]:
    return {"name": items.get(item_id, "unknown")}


@app.get("/items/")
async def list_items() -> dict[str, str]:
    return items

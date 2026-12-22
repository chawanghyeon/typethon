from fastapi import FastAPI
from fastapi.responses import UJSONResponse

app = FastAPI()


@app.get("/items/")
async def read_items() -> UJSONResponse:
    return UJSONResponse(content=[{"item_id": "Foo"}])

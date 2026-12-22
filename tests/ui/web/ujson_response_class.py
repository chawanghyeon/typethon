from fastapi import FastAPI
from fastapi.responses import UJSONResponse

app = FastAPI()


@app.get("/items/", response_class=UJSONResponse)
async def read_items() -> list[dict[str, str]]:
    return [{"item_id": "Foo"}]

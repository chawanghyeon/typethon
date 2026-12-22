from fastapi import FastAPI
from fastapi.openapi.utils import get_openapi

app = FastAPI()


@app.get("/items/")
async def read_items() -> list[str]:
    return ["Foo"]


def custom_openapi() -> dict[str, str]:
    return get_openapi(title="Custom title", version="2.5.0", routes=app.routes)


app.openapi = custom_openapi

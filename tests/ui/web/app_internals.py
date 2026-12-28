from fastapi import FastAPI
from fastapi.routing import APIRoute


class Timed(APIRoute):
    pass


app = FastAPI()
app.router.route_class = Timed


@app.get("/items/")
async def read_items() -> list[str]:
    return ["Foo"]


@app.get("/document")
async def read_document() -> int:
    return len(app.openapi())


def custom_openapi() -> dict[str, str]:
    if app.openapi_schema:
        return app.openapi_schema
    return {}


app.openapi = custom_openapi

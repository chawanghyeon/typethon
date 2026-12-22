from fastapi import FastAPI
from fastapi.openapi.docs import (
    get_redoc_html,
    get_swagger_ui_html,
    get_swagger_ui_oauth2_redirect_html,
)

TITLE = "Shop"

app = FastAPI(
    title=TITLE,
    docs_url=None,
    redoc_url=None,
    openapi_url="/api/schema.json",
    swagger_ui_oauth2_redirect_url="/auth/redirect",
    swagger_ui_init_oauth={"clientId": "shop<&>"},
    swagger_ui_parameters={"syntaxHighlight": False},
)


@app.get("/docs", include_in_schema=False)
async def swagger():
    return get_swagger_ui_html(
        openapi_url=app.openapi_url,
        title=app.title + " docs",
        oauth2_redirect_url=app.swagger_ui_oauth2_redirect_url,
        init_oauth=app.swagger_ui_init_oauth,
        swagger_ui_parameters={"docExpansion": "none", "persistAuthorization": True},
    )


@app.get("/plain-docs", include_in_schema=False)
async def plain_swagger():
    return get_swagger_ui_html(
        openapi_url="/api/schema.json",
        title=TITLE,
        swagger_favicon_url="/favicon.ico",
        oauth2_redirect_url="",
    )


@app.get(app.swagger_ui_oauth2_redirect_url, include_in_schema=False)
async def redirect():
    return get_swagger_ui_oauth2_redirect_html()


@app.get("/redoc", include_in_schema=False)
async def redoc():
    return get_redoc_html(
        openapi_url=app.openapi_url,
        title=app.title + " - ReDoc",
        redoc_favicon_url="/favicon.ico",
        with_google_fonts=False,
    )


@app.get("/redoc-fonts", include_in_schema=False)
def redoc_fonts():
    return get_redoc_html(openapi_url="/api/schema.json", title="Fonts")


@app.get("/items/{item_id}")
async def read_item(item_id: int) -> dict[str, int]:
    return {"item_id": item_id}

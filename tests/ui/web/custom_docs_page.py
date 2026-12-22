from fastapi import FastAPI
from fastapi.openapi.docs import get_swagger_ui_html

app = FastAPI(docs_url=None)


@app.get("/docs", include_in_schema=False)
async def custom_swagger_ui_html(title: str) -> str:
    return get_swagger_ui_html(openapi_url="/openapi.json", title=title)

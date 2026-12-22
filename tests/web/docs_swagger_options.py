from fastapi import FastAPI

app = FastAPI(
    title="Swagger options",
    swagger_ui_parameters={"syntaxHighlight": {"theme": "obsidian"}, "deepLinking": False, "tryItOutEnabled": True},
    swagger_ui_init_oauth={"clientId": "your-client-id", "scopes": ["a&b", "<c>"]},
    swagger_ui_oauth2_redirect_url="/docs/redirect",
    openapi_external_docs={"description": "More", "url": "https://example.com/docs"},
)


@app.get("/users/{username}")
async def read_user(username: str) -> dict[str, str]:
    return {"message": f"Hello {username}"}

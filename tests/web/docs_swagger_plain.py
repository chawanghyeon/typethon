from fastapi import FastAPI

app = FastAPI(swagger_ui_parameters={"deepLinking": False}, swagger_ui_oauth2_redirect_url=None)


@app.get("/users/{username}")
async def read_user(username: str) -> dict[str, str]:
    return {"message": f"Hello {username}"}

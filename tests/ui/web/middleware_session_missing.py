from fastapi import FastAPI, Request

app = FastAPI()


@app.get("/")
async def root(request: Request) -> dict[str, str]:
    return {"user": str(request.session.get("user", "nobody"))}

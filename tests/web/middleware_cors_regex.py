from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

app = FastAPI()
app.add_middleware(
    CORSMiddleware,
    allow_origins=["https://fixed.test"],
    allow_origin_regex=r"https://(www|api)\.example\.org(:\d+)?",
    allow_methods=["GET", "POST"],
    allow_headers=["x-token"],
    allow_credentials=True,
    max_age=30,
)


@app.get("/ping")
async def ping() -> dict[str, str]:
    return {"ping": "pong"}

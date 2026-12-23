from fastapi import FastAPI
from fastapi.middleware import Middleware
from fastapi.middleware.cors import CORSMiddleware
from fastapi.middleware.trustedhost import TrustedHostMiddleware
from pydantic import BaseModel


class Edge(BaseModel):
    anyone: list[str]
    methods: list[str]


def read_edge(name: str) -> Edge:
    return Edge(anyone=[name], methods=[name])


edge = read_edge("*")
headers = ["x-first"]
headers.append("x-second")

app = FastAPI(
    middleware=[
        Middleware(TrustedHostMiddleware, allowed_hosts=edge.anyone),
        Middleware(CORSMiddleware, allow_origins=edge.anyone, allow_methods=edge.methods, allow_headers=headers),
    ]
)


@app.get("/ping")
async def ping() -> dict[str, str]:
    return {"ping": "pong"}

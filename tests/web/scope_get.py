from fastapi import FastAPI, Request

app = FastAPI(
    root_path="/api/v1",
    servers=[
        {"url": "https://stag.example.com", "description": "Staging environment"},
        {"url": "https://prod.example.com", "description": "Production environment"},
    ],
    root_path_in_servers=False,
)


@app.get("/app")
def read_main(request: Request) -> dict[str, str]:
    return {"message": "Hello World", "root_path": request.scope.get("root_path")}


@app.get("/info")
def info(request: Request) -> dict[str, str]:
    return {"method": request.scope.get("method", "none"), "kind": request.scope["type"]}

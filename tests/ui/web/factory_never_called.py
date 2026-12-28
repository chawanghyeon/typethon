from fastapi import FastAPI


def create_app(title: str = "Shop") -> FastAPI:
    api = FastAPI(title=title)

    @api.get("/")
    def root() -> dict[str, str]:
        return {"status": "ok"}

    return api

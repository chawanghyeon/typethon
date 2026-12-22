from fastapi import FastAPI, Request

app = FastAPI()
app.state.name = "main"
sub = FastAPI()


@sub.get("/")
async def read(request: Request) -> dict[str, str]:
    return {"name": request.app.state.name}


app.mount("/sub", sub)

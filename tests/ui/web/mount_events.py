from fastapi import FastAPI

app = FastAPI()
sub = FastAPI()


@sub.on_event("startup")
async def boot() -> None:
    return


app.mount("/sub", sub)

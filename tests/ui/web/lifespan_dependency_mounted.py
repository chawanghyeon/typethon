from fastapi import Depends, FastAPI


def prepare() -> None:
    return


app = FastAPI()
sub = FastAPI(dependencies=[Depends(prepare, scope="lifespan")])


@sub.get("/")
def read() -> dict[str, str]:
    return {"ok": "yes"}


app.mount("/sub", sub)

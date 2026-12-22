from fastapi import APIRouter, FastAPI

app = FastAPI()
router = APIRouter()

app.frontend("/", directory="tests/web/data/site", fallback="404.html")
router.frontend("/", directory="tests/web/data/spa", fallback="index.html")
app.include_router(router, prefix="/app")
app.frontend("/plain/", directory="tests/web/data/site", fallback=None)
app.frontend("/gone", directory="tests/web/data/none", check_dir=False)

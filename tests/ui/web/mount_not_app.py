from fastapi import APIRouter, FastAPI

app = FastAPI()
router = APIRouter()

app.mount("/r", router)

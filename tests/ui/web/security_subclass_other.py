from fastapi import FastAPI
from fastapi.security import HTTPBearer


class Chatty(HTTPBearer):
    def make_authenticate_headers(self) -> dict[str, str]:
        return {}


app = FastAPI()

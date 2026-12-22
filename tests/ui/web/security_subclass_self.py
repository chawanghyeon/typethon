from fastapi import FastAPI, HTTPException
from fastapi.security import HTTPBearer


class Chatty(HTTPBearer):
    def make_not_authenticated_error(self) -> HTTPException:
        return HTTPException(status_code=403, detail=self.scheme_name)


app = FastAPI()

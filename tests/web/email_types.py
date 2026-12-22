from fastapi import FastAPI
from pydantic import BaseModel, EmailStr, NameEmail

app = FastAPI()


class Signup(BaseModel):
    email: EmailStr
    friends: list[EmailStr] = []
    sender: NameEmail | None = None


@app.get("/lookup")
async def lookup(email: EmailStr) -> dict[str, str]:
    return {"email": email}


@app.get("/optional")
async def optional(email: EmailStr | None = None) -> dict[str, str]:
    return {"email": "none" if email is None else email}


@app.post("/signup")
async def signup(body: Signup) -> Signup:
    return body


@app.get("/names")
async def names(sender: NameEmail) -> dict[str, str]:
    return {"name": sender.name, "email": sender.email, "text": str(sender)}

from datetime import datetime

from pydantic import BaseModel, ConfigDict


class Renamed(BaseModel):
    name: str

    class Config:
        orm_mode = True
        anystr_strip_whitespace = True


class Gone(BaseModel):
    name: str

    class Config:
        smart_union = True


class Frozen(BaseModel):
    name: str

    class Config:
        allow_mutation = False


class Open(BaseModel):
    name: str

    class Config:
        allow_mutation = True


class Encoded(BaseModel):
    at: datetime

    class Config:
        json_encoders = {datetime: str}


class Both(BaseModel):
    model_config = ConfigDict(frozen=True)
    name: str

    class Config:
        extra = "forbid"


def main() -> None:
    pass


if __name__ == "__main__":
    main()

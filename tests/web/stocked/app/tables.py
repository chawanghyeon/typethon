from sqlmodel import Field as Column
from sqlmodel import SQLModel


class Jar(SQLModel, table=True):
    code: str = Column(primary_key=True)
    shelf: str = Column(index=True)
    grams: int = 0

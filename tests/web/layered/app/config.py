from dataclasses import dataclass


@dataclass
class Settings:
    title: str
    limit: int


settings = Settings("Layered shop", 3)

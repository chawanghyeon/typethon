from models import Record


def make(name: str) -> Record:
    return Record(name, 1)

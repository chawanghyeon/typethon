from pydantic import BaseModel, Field, PrivateAttr

USED: list[int] = []


def take() -> int:
    global USED
    USED.append(len(USED) + 1)
    return len(USED)


def names() -> list[str]:
    return [f"n{take()}"]


class Batch(BaseModel):
    name: str
    serial: int = take()
    tags: list[str] = Field(default=names(), max_length=3)
    fresh: int = Field(default_factory=take)
    _mark: int = PrivateAttr(default=take())

    def mark(self) -> int:
        return self._mark


class Small(Batch):
    size: int = take()


def main() -> None:
    print(USED)
    first = Batch(name="a")
    first.tags.append("more")
    print(first, first.mark())
    second = Batch(name="b")
    print(second, second.mark())
    print(repr(Batch.model_validate_json('{"name": "c"}')))
    print(repr(Small(name="d", serial=9)))
    print(USED)


if __name__ == "__main__":
    main()

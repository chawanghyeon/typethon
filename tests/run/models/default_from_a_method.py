from pydantic import BaseModel


class Clock:
    def get(self, key: str) -> str:
        return key + "!"

    def seen(self) -> int:
        return len(self.get("seen"))


class Cache:
    def get(self, key: str) -> str:
        return TABLE[key]


clock = Clock()
FIRST = [clock.get("first"), Clock().get("made")]
EACH = [held.get("each") for held in [Clock(), Clock()]]


class Event(BaseModel):
    at: str = clock.get("now")
    size: int = clock.seen()


TABLE = {"now": "later"}
STORED = [Cache().get("now")]


def main() -> None:
    print(Event().model_dump(), Event(at="given").at)
    print(FIRST, EACH, STORED, TABLE)


if __name__ == "__main__":
    main()

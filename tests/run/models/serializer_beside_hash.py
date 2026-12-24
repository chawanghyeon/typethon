import hashlib

from pydantic import BaseModel, field_serializer

SEEN: list[str] = ["first"]


class Shown(BaseModel):
    name: str

    @field_serializer("name")
    def shown(self, v: str) -> str:
        global SEEN
        if len(SEEN) < 8:
            SEEN.append(v)
        return v


def hashed() -> None:
    for seen in SEEN:
        print(hashlib.sha256(seen.encode()).hexdigest()[:4])


def main() -> None:
    hashed()
    print(Shown(name="b").model_dump_json())
    print(SEEN)


if __name__ == "__main__":
    main()

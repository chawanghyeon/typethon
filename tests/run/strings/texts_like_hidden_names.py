from enum import Enum

from pydantic import BaseModel


class Prefix(Enum):
    MADE = ("ttw__x", 1)
    PLAIN = ("$x", 2)


class Mark(Enum):
    MADE = "ttw__x"


class Site(BaseModel):
    name: str = "ttw__name $name"
    raw: bytes = b"ttw__raw $raw"


def main() -> None:
    for prefix in Prefix:
        print(prefix.value[0], len(prefix.value[0]), prefix.value[1])
    print(Prefix.MADE.value[0] == Mark.MADE.value, Site().name, Site().raw)


if __name__ == "__main__":
    main()

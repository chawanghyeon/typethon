from dataclasses import dataclass
from typing import ClassVar


@dataclass
class Job:
    LIMIT: ClassVar[int] = 3
    name: str
    size: int = 1


def main() -> None:
    print(list(Job.__dataclass_fields__))
    print("LIMIT" in Job.__dataclass_fields__, "size" in Job.__dataclass_fields__)
    print(len(Job.__dataclass_fields__))
    print(Job("a"))


if __name__ == "__main__":
    main()

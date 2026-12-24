from dataclasses import dataclass, field

LOG: list[str] = []
TABLE: dict[str, list[int]] = {}
SEEN: set[int] = set()
COUNT = 0


@dataclass
class Box:
    items: list[int] = field(default_factory=list)

    def add(self, n: int) -> None:
        """Adds one item."""
        SEEN.add(n)
        print(n, len(self.items))


def fill() -> None:
    TABLE["k"] = [1]
    TABLE.setdefault("l", []).append(2)


def through_a_name(k: str) -> None:
    held = TABLE[k]
    held.append(2)


def in_a_loop() -> None:
    for items in TABLE.values():
        items.append(3)


def in_a_nested_function() -> None:
    def add(n: int) -> None:
        LOG.append(str(n))

    add(3)
    add(4)


def beside_another() -> None:
    global COUNT
    COUNT += 1
    LOG.append("x")


def reads() -> int:
    return len(LOG) + len(TABLE) + COUNT


def calls() -> None:
    fill()
    beside_another()


def main() -> None:
    calls()
    through_a_name("k")
    in_a_loop()
    in_a_nested_function()
    Box().add(5)
    print(LOG, TABLE, SEEN, reads())


if __name__ == "__main__":
    main()

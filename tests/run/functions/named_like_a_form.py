from dataclasses import dataclass, field


@dataclass
class Bag:
    items: list[str] = field(default_factory=list)


def unique(items: list[str]) -> list[str]:
    return sorted(set(items))


def auto(count: int, unique: bool = True) -> str:
    return f"{count} {unique}"


def asdict(bag: Bag) -> dict[str, list[str]]:
    own = {"items": unique(bag.items)}
    return own


def borrow(text: str) -> str:
    return text.upper()


def main() -> None:
    bag = Bag(["b", "a", "b"])
    print(unique(bag.items), auto(2), auto(3, unique=False))
    print(asdict(bag), borrow("x"), list(map(borrow, ["y"])))


if __name__ == "__main__":
    main()

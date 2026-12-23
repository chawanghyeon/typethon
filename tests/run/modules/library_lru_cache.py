from functools import cache, lru_cache


class Settings:
    def __init__(self, name: str) -> None:
        print("loading", name)
        self.name: str = name
        self.tags: list[str] = ["a"]


@lru_cache
def get_settings() -> Settings:
    return Settings("app")


@cache
def names() -> list[str]:
    print("names")
    return ["x", "y"]


@lru_cache(maxsize=2)
def doubled(n: int) -> int:
    print("body", n)
    return n * 2


@lru_cache
def joined(a: str, n: int) -> str:
    print("join", a, n)
    return a * n


def main() -> None:
    print(get_settings().name, get_settings().tags, names(), len(names()))
    settings = get_settings()
    print(settings.name)
    for n in (1, 2, 1, 3, 1, 2, 2, 3):
        print(doubled(n))
    print(joined("a", 2), joined("a", 2), joined("b", 1))


if __name__ == "__main__":
    main()

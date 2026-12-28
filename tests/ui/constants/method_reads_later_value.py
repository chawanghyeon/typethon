class Cache:
    def get(self, key: str) -> str:
        return TABLE[key]


class Plain:
    def get(self, key: str) -> str:
        return key


class Holder:
    def __init__(self) -> None:
        self.cache = Cache()

    def first(self) -> str:
        return self.cache.get("first")


cache = Cache()
plain = [Plain()]
KNOWN = [cache.get("known")]
FINE = [plain[0].get("fine")]
HELD = [Holder().first()]
TABLE = {"known": "a", "first": "b"}


def main() -> None:
    print(KNOWN, FINE, HELD, TABLE)


if __name__ == "__main__":
    main()

from typing import Protocol


class Store(Protocol):
    def get(self, key: str) -> str | None: ...
    def put(self, key: str, value: str) -> None: ...


class Memory:
    def __init__(self) -> None:
        self.data: dict[str, str] = {}

    def get(self, key: str) -> str | None:
        return self.data.get(key)

    def put(self, key: str, value: str) -> None:
        self.data[key] = value


class Log:
    def __init__(self) -> None:
        self.lines: list[str] = []

    def get(self, key: str) -> str | None:
        return f"{key}:{len(self.lines)}"

    def put(self, key: str, value: str) -> None:
        self.lines.append(f"{key}={value}")


class Service:
    def __init__(self, store: Store) -> None:
        self.store: Store = store

    def save(self, key: str, value: str) -> None:
        self.store.put(key, value)

    def load(self, key: str) -> str:
        return self.store.get(key) or "none"


def make(kind: str) -> Store:
    return Memory() if kind == "memory" else Log()


def main() -> None:
    for kind in ("memory", "log"):
        s = Service(make(kind))
        s.save("a", "1")
        print(s.load("a"), s.load("b"))
    stores: dict[str, Store] = {"m": Memory(), "l": Log()}
    for name, st in stores.items():
        st.put(name, "x")
    print([st.get("m") for st in stores.values()])


if __name__ == "__main__":
    main()

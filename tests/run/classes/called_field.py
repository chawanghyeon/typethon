from typing import Any, Self

from typethon import inout


class Memory:
    def __init__(self) -> None:
        self.asked: int = 0

    def __call__(self, by: int = 1) -> int:
        return self.asked + by


class Counter:
    def __init__(self) -> None:
        self.asked: int = 0

    def __call__(self: inout[Self]) -> int:
        self.asked += 1
        return self.asked


class Bot:
    def __init__(self) -> None:
        self.memory: Memory = Memory()
        self.counter: Counter = Counter()

    def go(self: inout[Self]) -> str:
        return f"{self.memory(2)} {self.memory()} {self.counter()} {self.counter()}"


def tables(cfg: dict[str, Any]) -> list[dict[str, Any]]:
    return [dict(cfg.get(name) or {}) for name in sorted(cfg)]


def main() -> None:
    bot = Bot()
    print(bot.go(), bot.memory(by=5), bot.counter())
    cfg: dict[str, Any] = {"a": {"k": [1]}, "b": None, "c": {}}
    made = tables(cfg)
    made[0]["n"] = 2
    print(made, cfg, dict(cfg["a"] or {}), dict(cfg.get("z", {}) or {"q": 1}))
    pairs: Any = [["p", 1], ["q", 2]]
    print(dict(pairs or {}))


if __name__ == "__main__":
    main()

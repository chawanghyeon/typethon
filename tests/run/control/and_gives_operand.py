class P:
    def __init__(self, ok: bool, name: str, best: "str | None") -> None:
        self.ok: bool = ok
        self.name: str = name
        self.best: str | None = best

    def both(self, other: "P") -> bool:
        return self.ok and other.ok and bool(self.name)

    def label(self) -> str:
        return (self.ok and self.name) or "none"

    def first(self) -> str | None:
        return self.best and self.best.upper()


def noisy(x: int) -> int:
    print("noisy", x)
    return x


def main() -> None:
    a, b = P(True, "a", None), P(False, "b", "z")
    print(a.both(b), a.both(a), a.label(), b.label(), a.first(), b.first())
    print(
        noisy(0) and noisy(1),
        noisy(2) and noisy(3),
        (noisy(0) and noisy(4)) or noisy(5),
        (noisy(6) and noisy(7)) or noisy(8),
    )
    xs = [1, 2]
    print(xs and xs[0], (a.ok and "A") or "B", (b.ok and "A") or "B", (len(xs) > 1 and "many") or "few")
    print(a.ok and (b.ok or a.ok), (a.ok or b.ok) and len(xs) > 1)


if __name__ == "__main__":
    main()

class Owners:
    def __init__(self) -> None:
        self.named: dict[int, str] = {1: "ann", 2: "bo"}

    def has(self, name: str) -> bool:
        return name in self.named.values()

    def values(self) -> str:
        return "abc"


def asked(n: int) -> str:
    print("asked", n)
    return "bo" if n else "no"


def main() -> None:
    owners = Owners()
    print(owners.has("ann"), owners.has("cy"), "cy" not in owners.named.values(), "ab" in owners.values())
    lists = {"a": [1, 2], "b": [3]}
    print([3] in lists.values(), [4] in lists.values(), "a" in lists.keys(), "c" not in lists.keys())
    print(asked(1) in owners.named.values(), asked(0) not in owners.named.values())
    print((1, "ann") in owners.named.items(), (1, "bo") in owners.named.items())
    counts = {"x": 1.5, "y": 2.0}
    print(2.0 in counts.values(), sum(1 for v in range(4) if v / 2 in counts.values()))
    if "bo" in owners.named.values() and 1 in owners.named.keys():
        owners.named[3] = "cy"
    print(owners.has("cy"), {k: k in owners.named.keys() for k in range(5)})


if __name__ == "__main__":
    main()

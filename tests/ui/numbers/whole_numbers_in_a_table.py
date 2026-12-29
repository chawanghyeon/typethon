FEEDS = {
    "hay": {"energy": 8.9, "protein": 95},
    "soya": {"energy": 13.7, "protein": 480.5},
}
SHOWN = {"a": {"x": 1.5, "y": 2}}


def cost(name: str, kg: float) -> float:
    if name not in FEEDS:
        return 0.0
    return kg * FEEDS[name]["protein"] / FEEDS["soya"]["energy"]


def main() -> None:
    print(f"{cost('hay', 2.0):.3f} {cost('straw', 1.0):.3f}")
    print(SHOWN["a"]["y"])


if __name__ == "__main__":
    main()

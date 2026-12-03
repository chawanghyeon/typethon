def main() -> None:
    x: int | None = 3
    if x is not None:
        x = None
        print(x + 1)

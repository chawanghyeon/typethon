def step(v: int | str) -> int:
    if isinstance(v, int):
        v = "reset"
        return v + 1
    return 0


def main() -> None:
    print(step(1))


if __name__ == "__main__":
    main()

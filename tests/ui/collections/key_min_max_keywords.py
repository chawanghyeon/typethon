def f(xs: list[str]) -> None:
    print(max(sorted(xs), key=len, default=str(len(xs))))


def main() -> None:
    f(["b", "a"])


if __name__ == "__main__":
    main()

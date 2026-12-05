def main() -> None:
    x: str | None = "a"
    if x is not None:
        y = x
    print(x)


if __name__ == "__main__":
    main()

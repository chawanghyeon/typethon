def main() -> None:
    x: list[str] | None = ["a"]
    if x is not None:
        y = x
        y.append("b")
    print(x)


if __name__ == "__main__":
    main()

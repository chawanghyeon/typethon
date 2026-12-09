def main() -> None:
    d: dict[str, list[int]] = {"a": [1, 2]}
    xs: list[int] | None = d.get("a")
    print(xs)


if __name__ == "__main__":
    main()

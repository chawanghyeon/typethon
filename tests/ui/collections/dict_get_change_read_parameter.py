def grow(d: dict[str, list[int]]) -> None:
    x = d.get("a")
    if x is not None:
        x.append(3)


def main() -> None:
    d: dict[str, list[int]] = {"a": [1, 2]}
    grow(d)
    print(d)


if __name__ == "__main__":
    main()

def main() -> None:
    d: dict[str, list[int]] = {"a": [1, 2]}
    print(d.get("b", [0]))


if __name__ == "__main__":
    main()

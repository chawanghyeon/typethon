def main() -> None:
    d: dict[str, list[int]] = {"a": [1, 2]}
    x = d.get("a")
    d["a"] = [9]
    print(x)


if __name__ == "__main__":
    main()

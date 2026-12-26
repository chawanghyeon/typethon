def main() -> None:
    after = None
    if after is None:
        print("a")
    if after is not None:
        print("b")
    print(1 if after is None else 2)
    print(1 if not after else 2)


if __name__ == "__main__":
    main()

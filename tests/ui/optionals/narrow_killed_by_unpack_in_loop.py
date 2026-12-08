def main() -> None:
    x: int | None = 5
    z: int | None = None
    if x is not None:
        for i in range(2):
            print(x + 1)
            x, y = z, 0


if __name__ == "__main__":
    main()

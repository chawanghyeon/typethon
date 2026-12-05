def main() -> None:
    x: int | None = 5
    n = 0
    if x is not None:
        while x > 0:
            print("iter", x)
            x = None
            n += 1
            if n > 3:
                break


if __name__ == "__main__":
    main()

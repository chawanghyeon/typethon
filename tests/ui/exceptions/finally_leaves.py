def first(xs: list[int]) -> int:
    try:
        return xs[0]
    finally:
        return 0


def main() -> None:
    for i in range(3):
        try:
            print(first([i]))
        finally:
            for _ in range(2):
                break
            continue


if __name__ == "__main__":
    main()

def f(n: int) -> None:
    e = [n]
    for i in range(3):
        try:
            raise ValueError("x")
        except ValueError as e:
            continue
    print(e)


def main() -> None:
    f(1)


if __name__ == "__main__":
    main()

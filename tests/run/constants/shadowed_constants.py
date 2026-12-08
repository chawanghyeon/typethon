N = 10
E = 3


def caught() -> None:
    try:
        raise ValueError("boom")
    except ValueError as E:
        print(E)


def main() -> None:
    xs = [3, 1, 2]
    print(sorted(xs, key=lambda N: -N), max(xs, key=lambda N: N % 3), N, E)
    caught()


if __name__ == "__main__":
    main()

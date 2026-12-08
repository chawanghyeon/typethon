N = 3


def main() -> None:
    xs = [1, 2]
    print([N + x for x in xs])
    print([N for N in xs])
    print([N * k for N in range(N) for k in xs if N > 0])
    print(N)


if __name__ == "__main__":
    main()

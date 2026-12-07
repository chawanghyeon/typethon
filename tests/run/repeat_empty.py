def main() -> None:
    xs: list[int] = []
    s = ""
    n = 4611686018427387904
    print(len(xs * n), len(n * xs), len(s * n), len(n * s))
    xs *= n
    s *= n
    print(xs, len(s))


if __name__ == "__main__":
    main()

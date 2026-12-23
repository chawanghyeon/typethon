def main() -> None:
    n = 1
    s = "a"
    xs = [1]
    calls: list[str] = []

    def counted() -> int:
        nonlocal n
        n += 10
        return 1

    def added() -> list[int]:
        xs.append(2)
        return [3]

    def noted() -> str:
        calls.append(s)
        return "b"

    n += counted()
    xs += added()
    s += noted()
    s += noted()
    print(n, xs, s, calls)


if __name__ == "__main__":
    main()

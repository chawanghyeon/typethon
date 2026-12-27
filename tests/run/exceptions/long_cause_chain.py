def chained(count: int) -> Exception:
    last: Exception = ValueError("0")
    for i in range(1, count):
        try:
            raise ValueError(str(i)) from last
        except ValueError as e:
            last = e
    return last


def main() -> None:
    last = chained(100000)
    print(last, repr(last.__cause__))
    last = ValueError("end")
    print(last)


if __name__ == "__main__":
    main()

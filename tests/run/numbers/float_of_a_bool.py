def share(marks: list[bool]) -> float:
    return sum([float(mark) for mark in marks], 0.0) / len(marks)


def main() -> None:
    print(float(True), float(3 > 4), share([True, False, True, True]))


if __name__ == "__main__":
    main()

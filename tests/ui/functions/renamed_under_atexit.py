import atexit


def report(title: str, list: list[int]) -> None:
    print(title, len(list))
    for item in list:
        print("-", item)


def main() -> None:
    report("now", list=[1])
    atexit.register(report, "at the end", list=[4, 5])
    print("main is done")


if __name__ == "__main__":
    main()

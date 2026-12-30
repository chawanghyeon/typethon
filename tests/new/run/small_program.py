def add(a: int, b: int) -> int:
    return a + b


def main() -> None:
    print(add(1, 2), "hi", 1.5)
    name = "x" + "y"
    print(name * 3, name == "xy")
    try:
        print(1 // 0)
    except ZeroDivisionError as error:
        print("caught", error)


if __name__ == "__main__":
    main()

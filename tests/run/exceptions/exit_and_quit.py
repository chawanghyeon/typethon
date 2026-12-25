def leave(code: int | None) -> None:
    if code is None:
        quit()
    exit(code)


def positive(n: int) -> int:
    if n > 0:
        return n
    exit(f"not positive: {n}")


def left(way: int) -> str:
    try:
        if way == 0:
            exit()
        elif way == 1:
            exit(None)
        elif way == 2:
            quit(4)
        elif way == 3:
            exit("text")
        elif way == 4:
            exit(code=5)
        leave(None if way == 5 else way)
    except SystemExit as e:
        return f"[{e.code}]"
    return "stayed"


def main() -> None:
    for way in range(8):
        print(way, left(way))
    print(positive(3))
    try:
        positive(-1)
    except SystemExit as e:
        print(e)
    finally:
        print("done")


if __name__ == "__main__":
    main()

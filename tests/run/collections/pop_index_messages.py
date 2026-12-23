def main() -> None:
    xs: list[int] = []
    for index in (0, -1, 4):
        try:
            print(xs.pop(index))
        except IndexError as e:
            print(e)
    try:
        del xs[0]
    except IndexError as e:
        print(e)
    xs.append(7)
    try:
        print(xs.pop(3))
    except IndexError as e:
        print(e)
    print(xs.pop(-1), xs)


if __name__ == "__main__":
    main()

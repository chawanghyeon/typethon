def main() -> None:
    s = {1, 2}
    t = {(1, True), (2, False)}
    print(len(s), s.pop(), len(t), t.pop())
    s.clear()
    try:
        s.pop()
    except KeyError as e:
        print("empty", e)


if __name__ == "__main__":
    main()

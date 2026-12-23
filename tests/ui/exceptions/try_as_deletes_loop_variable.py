def main() -> None:
    for e in [1, 2]:
        print("first", e)
    for e in [3, 4]:
        try:
            if e == 3:
                raise ValueError("x")
        except ValueError as e:
            print("caught", e)
        print("after", e)


if __name__ == "__main__":
    main()

def main() -> None:
    e = ValueError("x")
    e.add_note("not in a handler")
    print(e)


if __name__ == "__main__":
    main()

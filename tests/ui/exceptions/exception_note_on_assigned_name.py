def main() -> None:
    try:
        raise ValueError("x")
    except ValueError as e:
        e.add_note("first")
        e = ValueError("y")
        print(e)
        raise


if __name__ == "__main__":
    main()

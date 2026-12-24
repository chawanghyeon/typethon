def main() -> None:
    try:
        raise ValueError("v")
    except ValueError as e:
        print(len(e.exceptions))


if __name__ == "__main__":
    main()

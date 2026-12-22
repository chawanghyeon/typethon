def main() -> None:
    n = 3
    try:
        raise ValueError("a") from n
    except ValueError as e:
        print(e)


if __name__ == "__main__":
    main()

def main() -> None:
    with open("data.bin", "rb") as f:
        print(f.read())


if __name__ == "__main__":
    main()

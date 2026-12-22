def main() -> None:
    with open("data.bin", "rb", encoding="utf-8") as f:
        print(f.read())


if __name__ == "__main__":
    main()

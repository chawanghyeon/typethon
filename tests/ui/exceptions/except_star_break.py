def main() -> None:
    for text in ["1", "x"]:
        try:
            print(int(text))
        except* ValueError:
            break


if __name__ == "__main__":
    main()

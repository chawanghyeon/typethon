def main() -> None:
    sep = "-"
    with open("data.txt", "w") as f:
        print("a", "b", sep=sep, file=f)


if __name__ == "__main__":
    main()

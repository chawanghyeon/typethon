def main() -> None:
    sep = ", "
    print(1, 2, 3, sep=sep)
    print("a", "b", sep="")
    print("no newline", end="")
    print(" then", end="!\n")
    print(1, "x", 2.5, sep=" | ", end=" <\n")
    print(end="")
    for i in range(3):
        print(i, end=" " if i < 2 else "\n")


if __name__ == "__main__":
    main()

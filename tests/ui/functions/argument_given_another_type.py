def write(name, amount):
    print(name, str(amount))


def ask(answer: str) -> None:
    while True:
        amount = answer.strip()
        try:
            amount = float(amount)
            break
        except ValueError:
            print("no")
    write("a", amount)


def main() -> None:
    ask("2.5")


if __name__ == "__main__":
    main()

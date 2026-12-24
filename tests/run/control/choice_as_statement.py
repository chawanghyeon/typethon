def say(text: str) -> None:
    print("say", text)


def count(text: str) -> int:
    print("count", text)
    return len(text)


def main() -> None:
    for n in range(4):
        say("odd") if n % 2 else count("even")
        n > 1 and say("big")
        n > 1 or say("small")
        n > 0 and n < 3 and count("middle")
        say("zero") if n == 0 else say("one") if n == 1 else count("more")


if __name__ == "__main__":
    main()

def doubled(x):
    return x + x


def squared(x):
    return x * x


def shout(text):
    return text.upper() + "!"


def whisper(text):
    return text.lower()


VOICES = {"loud": shout, "soft": whisper}


def main() -> None:
    actions = {"double": doubled, "square": squared}
    for name, action in actions.items():
        print(name, action(4))
    print(actions["square"](5))
    voice = VOICES["loud"]
    print(voice("Hey"), VOICES["soft"]("Hey"))


if __name__ == "__main__":
    main()

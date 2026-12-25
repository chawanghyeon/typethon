from collections.abc import Callable

from tools import LIMIT


def say(text: str, voice: Callable[[str], str] | None = None) -> str:
    if voice is None:
        from tools import shout as voice
    return voice(text)


def pick(loud: bool) -> str:
    if loud:
        from tools import shout as chosen
    else:
        from tools import whisper as chosen
    return chosen("Hello")


def bare(text: str) -> str:
    from tools import whisper

    return whisper(text)


def main() -> None:
    print(say("hello"), say("hello", lambda t: t[::-1]), pick(True), pick(False), bare("HI"), LIMIT)


if __name__ == "__main__":
    main()

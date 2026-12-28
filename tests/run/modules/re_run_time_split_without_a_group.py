import re


def pieces(marks: list[str], text: str) -> str:
    try:
        return "/".join(re.compile("|".join(marks)).split(text))
    except re.error as e:
        return f"re.error: {e}"


def main() -> None:
    print(pieces([",", ";"], "a,b;c"))
    print(pieces(["(,)", "(;)"], "a,b;c"))
    print(re.split(r"(,)|(;)", "a,b;c"))


if __name__ == "__main__":
    main()

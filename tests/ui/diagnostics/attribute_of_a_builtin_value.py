def numbers_in(text: str) -> list[int]:
    found: list[int] = []
    for part in text.split(","):
        cleaned = part.strip()
        if cleaned.isdigit:
            found.append(int(cleaned))
    return found


def greeting(user: dict[str, str]) -> str:
    return "Hello, " + user.name


def main() -> None:
    print(numbers_in("3, 14, 15, x"))
    print(greeting({"name": "Ada", "role": "admin"}))


if __name__ == "__main__":
    main()

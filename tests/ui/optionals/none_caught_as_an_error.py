import re


def year(text: str) -> str:
    try:
        return re.search(r"\d{4}", text).group(0)
    except AttributeError:
        return "no year"


def owner(names: dict[int, str], number: int) -> str:
    found = names.get(number)
    try:
        if number > 0:
            return found.upper()
    except (KeyError, AttributeError):
        return "nobody"
    return "no number"


def main() -> None:
    print(year("born 1987"), year("unknown"))
    print(owner({1: "ann"}, 1), owner({1: "ann"}, 2))


if __name__ == "__main__":
    main()

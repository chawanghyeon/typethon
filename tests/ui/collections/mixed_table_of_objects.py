import re

RULES = [
    {"vendor": "a", "price": 0.5, "patterns": [re.compile("x+")]},
    {"vendor": "b", "price": 1.5, "patterns": []},
]


def main() -> None:
    for rule in RULES:
        print(rule["vendor"])


if __name__ == "__main__":
    main()

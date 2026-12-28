from datetime import datetime


def read(text: str, form: str) -> None:
    try:
        print(ascii(text), datetime.strptime(text, form))
    except ValueError as e:
        print(ascii(text), "ValueError", ascii(str(e)))


def main() -> None:
    read("2024-01-02\u00a003:04", "%Y-%m-%d %H:%M")
    read("2024-01-02 \u2009 03:04", "%Y-%m-%d %H:%M")
    read("2024-01-02 03:04", "%Y-%m-%d\u00a0%H:%M")
    read("2024-01-02\u200b03:04", "%Y-%m-%d %H:%M")
    read("2024\u3000", "%Y")
    read("2024\u3000", "%Y ")
    read("YEAR 2024", "year %Y")
    read("\u00c9T\u00c9 2024", "\u00e9t\u00e9 %Y")
    read("2024 \u0433\u043e\u0434", "%Y \u0413\u041e\u0414")
    read("2024\u5e743\u6708", "%Y\u5e74%m\u6708")
    read("2024 \u0100\u0101\u0178", "%Y \u0101\u0100\u00ff")
    read("2024 \u1e9e", "%Y \u00df")
    read("2024 ete", "%Y \u00e9t\u00e9")
    read("2024 \u4e00", "%Y \u4e01")


if __name__ == "__main__":
    main()

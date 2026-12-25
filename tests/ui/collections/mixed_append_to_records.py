from typing import Any


def rot(s: str) -> str:
    return s[::-1]


def found(text: str) -> list:
    out = [{"text": text, "via": "raw"}]
    if text:
        out.append({"text": rot(text), "via": "ROT13", "strict": True})
    return out


def main() -> None:
    x: Any = 1
    print(x, found("ab"))


if __name__ == "__main__":
    main()

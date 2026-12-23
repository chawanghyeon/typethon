import re


def host(line: str) -> str:
    found = re.fullmatch(r"(\S+) (\d+)?", line)
    if found is None:
        return "none"
    client = found.group(1)
    if client is None or found.group(2) is None:
        return "part"
    return client


def port(size: int) -> int:
    return size if size is not None else 0


def main() -> None:
    print(host("a 1"), port(2))


if __name__ == "__main__":
    main()

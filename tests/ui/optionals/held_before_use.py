import sys


def sync(source: str, target: str) -> str:
    return f"{source} -> {target}"


def latest(n: int) -> str | None:
    return None if n > 3 else f"v{n}"


def largest(xs: list[int]) -> str:
    top = max(xs) or 1.5
    return str(top)


def main() -> None:
    version = latest(len(sys.argv))
    print(sync("x", version))
    most = max([1, 2]) if version else None
    if most > 1:
        print("many")
    print(largest([3, 4]))


if __name__ == "__main__":
    main()

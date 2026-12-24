import re


def make_text(n: int, seed: int) -> str:
    names = ["alpha", "beta", "gamma", "delta", "omega"]
    records: list[str] = []
    for _ in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        name = names[seed % len(names)]
        year = 1990 + seed % 37
        records.append(f"{name}{seed % 101};  {year}-{seed // 37 % 12 + 1:02d}-{seed // 444 % 28 + 1:02d}")
    return ",   ".join(records)


def checksum(pieces: list[str]) -> int:
    total = 0
    for piece in pieces:
        total = (total * 31 + len(piece)) % 1000000007
    return total


def main() -> None:
    n_records = 10000
    text = make_text(n_records, 42)
    swapped = re.sub(r"(\d{4})-(\d{2})-(\d{2})", r"\3/\2/\1", text)
    tidy = re.sub(r"\s+", " ", swapped)
    pieces = re.split(r"[;,] ?", tidy)
    print(len(text), len(swapped), len(tidy))
    print(len(pieces), checksum(pieces), pieces[0], pieces[1])


if __name__ == "__main__":
    main()

def make_rows(n: int, seed: int) -> str:
    names = ["alpha", "beta", "gamma", "delta", "omega"]
    rows: list[str] = []
    for _ in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        name = names[seed % len(names)]
        rows.append(f"  {name}{seed % 89} , {seed % 1000},{seed // 1000 % 500} , in  stock at {name} ")
    return "\n".join(rows)


def clean(text: str) -> str:
    rows: list[str] = []
    for line in text.split("\n"):
        fields = [field.strip() for field in line.split(",")]
        total = int(fields[1]) + int(fields[2])
        note = "-".join(fields[3].split())
        rows.append(";".join([fields[0], str(total), note]))
    return "\n".join(rows)


def main() -> None:
    n_rows = 10000
    cleaned = clean(make_rows(n_rows, 42))
    total = 0
    for line in cleaned.split("\n"):
        total += int(line.split(";")[1])
    print(len(cleaned), total)
    print(cleaned[:30])


if __name__ == "__main__":
    main()

def make_keys(n: int, seed: int) -> list[str]:
    keys: list[str] = []
    for _ in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        keys.append(f"user{seed}")
    return keys


def main() -> None:
    n_keys = 30000
    keys = make_keys(n_keys, 42)
    visits: dict[str, int] = {}
    for i, key in enumerate(keys):
        visits[key] = i
    print(len(visits))
    total = 0
    for i, key in enumerate(keys):
        total += visits[key] * (i % 3)
    print(total)
    for i in range(0, len(keys), 2):
        del visits[keys[i]]
    print(len(visits), sum(visits.values()))
    left = 0
    present = 0
    for key in keys:
        left += visits.get(key, -1)
        if key in visits:
            present += 1
    print(left, present)


if __name__ == "__main__":
    main()

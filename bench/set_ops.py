def make_ids(n: int, limit: int, seed: int) -> set[int]:
    ids: set[int] = set()
    for _ in range(n):
        seed = (seed * 1103515245 + 12345) % 2147483648
        ids.add(seed % limit)
    return ids


def main() -> None:
    n_ids = 50000
    limit = n_ids * 2
    readers = make_ids(n_ids, limit, 42)
    writers = make_ids(n_ids, limit, 7)
    both = readers & writers
    either = readers | writers
    readers_only = readers - writers
    print(len(readers), len(writers))
    print(len(both), sum(both))
    print(len(either), sum(either))
    print(len(readers_only), sum(readers_only))
    quiet = 0
    writers_only = 0
    for i in range(limit):
        if i not in either:
            quiet += 1
        elif i in writers and i not in readers:
            writers_only += 1
    print(quiet, writers_only)


if __name__ == "__main__":
    main()

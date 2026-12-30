def paths(rows: list[tuple[int, str]]) -> list[str]:
    path = []
    out: list[str] = []
    for level, tag in rows:
        if level == 0:
            path = []
            continue
        path = path[: level - 1] + [tag]  # noqa: RUF005
        out.append(".".join(path))
    return out


def grown(n: int) -> list[int]:
    xs = []
    for i in range(n):
        xs = xs + [i]  # noqa: RUF005
    ys = []
    for i in range(n):
        ys = [i] + ys  # noqa: RUF005
    zs = []
    for i in range(n):
        zs = [i, *zs]
    ws = []
    for i in range(n):
        ws = [*ws[-2:], i]
    return xs + ys + zs + ws


def grouped(words: list[str]) -> list[list[str]]:
    part = []
    out: list[list[str]] = []
    for word in words:
        if word == "|":
            out.append(part)
            part = []
            continue
        part.append(word)
    out.append(part)
    return out


def main() -> None:
    print(grouped(["a", "b", "|", "|", "c"]))
    print(paths([(1, "a"), (2, "b"), (2, "c"), (0, ""), (1, "d")]), grown(3))


if __name__ == "__main__":
    main()

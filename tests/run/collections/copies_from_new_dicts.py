def make() -> dict[str, list[int]]:
    return {"b": [1], "a": [2]}


def rows() -> list[list[int]]:
    return [[1], [2]]


def main() -> None:
    out: list[list[int]] = []
    for r in rows():
        out.append(r)
    out += [r for r in rows()]
    out.extend(rows())
    print(out)
    for k, v in make().items():
        out.append(v.copy())
        print(k)
    for v in make().values():
        out.append(v.copy())
    print(out)
    print(list(make().values()))
    print([v for v in make().values()])


if __name__ == "__main__":
    main()

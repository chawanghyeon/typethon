from pathlib import Path


def need(v: str) -> Path:
    return Path(v)


def find(v: str) -> Path | None:
    return Path(v) if v else None


def work(vs: list[str]) -> list[str]:
    out: list[str] = []
    for v in vs:
        dep = need(v)
        out.append(str(dep))
    for v in vs:
        dep = find(v)
        if dep:
            out.append(dep.name)
    for v in vs:
        dep = need(v + "x")
        out.append(dep.name)
    return out


def main() -> None:
    print(work(["a", ""]))


if __name__ == "__main__":
    main()

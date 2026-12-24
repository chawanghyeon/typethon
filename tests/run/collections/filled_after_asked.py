import re


def refs(html: str) -> list[str]:
    out: list[str] = []
    seen = set()
    for part in html.split(";"):
        m = re.search(r"a(\d)", part) or re.search(r"b(\d+)", part)
        if not m or m.group(1) in seen:
            continue
        ref = m.group(1)
        seen.add(ref)
        out.append(ref)
    return out


def last(rows: list[tuple[str, int]]) -> list[tuple[str, tuple[int, str]]]:
    latest = {}
    for name, n in rows:
        key = (n, name)
        if name not in latest or key > latest[name][0]:
            latest[name] = (key, n, name)
    latest_dict = {k: (a, b) for k, (_, a, b) in latest.items()}
    return sorted(latest_dict.items())


def bad(n: int) -> list[str]:
    return [str(n)] * n


def fails(present: bool) -> dict[str, list[str]]:
    failures = []
    if present:
        failures += bad(1)
    failures += bad(3)
    by = {}
    for f in failures:
        by.setdefault(f, []).append(f)
    return by


def extended() -> list[int]:
    xs = []
    if len(xs) > 3:
        return xs
    xs.extend([1, 2])
    return xs


def main() -> None:
    print(refs("a1;b22;a1;c;b3"), last([("a", 1), ("b", 2), ("a", 3)]), fails(True), extended())


if __name__ == "__main__":
    main()

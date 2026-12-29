from dataclasses import dataclass


@dataclass
class F:
    rule: str
    level: int


def peel(findings: list[F]) -> list[str]:
    remaining = [f for f in findings if f.level]
    out: list[str] = []
    while remaining:
        first = remaining[0]
        out.append(first.rule)
        still = [f for f in remaining if f.rule != first.rule]
        remaining = still
        print(len(remaining))
    return out


def waves(findings: list[F]) -> int:
    wave = [f for f in findings if f.level == 1]
    n = 0
    while wave:
        n += 1
        following = [f for f in findings if f.level == wave[0].level + 1]
        for f in wave:
            print(f.rule)
        wave = following
    return n


def main() -> None:
    fs = [F("a", 1), F("b", 2), F("a", 2), F("c", 3)]
    print(peel(fs), waves(fs))
    keep = [f for f in fs if f.level > 1]
    other = [f for f in fs if f.level < 2]
    keep = other
    print(keep)


if __name__ == "__main__":
    main()

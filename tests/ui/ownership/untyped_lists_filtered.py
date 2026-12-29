import argparse
import json
from dataclasses import dataclass, field


@dataclass
class Finding:
    rule: str
    level: int
    notes: list[str] = field(default_factory=list)


def load(text):
    return [Finding(r["rule"], r["level"]) for r in json.loads(text)]


def fatal(findings, only):
    if only:
        findings = [f for f in findings if f.level > 2]
    return len(findings)


def diagnose(text, only):
    findings = load(text)
    if only:
        findings = [f for f in findings if f.level > 2]
    return sorted(findings, key=lambda f: f.level)


def top(findings, n):
    ranked = sorted(findings, key=lambda f: -f.level)
    return ranked[:n]


def pick(rows, name):
    rows = [r for r in rows if r["name"] == name]
    rows = sorted(rows, key=lambda r: r["n"])
    return rows


def peel(findings):
    remaining = list(findings)
    out = []
    while remaining:
        first = remaining[0]
        out.append(first.rule)
        still = [f for f in remaining if f.rule != first.rule]
        remaining = still
    return out


def main():
    text = '[{"rule": "a", "level": 3}, {"rule": "b", "level": 1}, {"rule": "a", "level": 5}]'
    found = diagnose(text, True)
    print(len(found), fatal(found, True), [f.rule for f in top(found, 1)])
    print(pick([{"name": "a", "n": 2}, {"name": "b", "n": 1}, {"name": "a", "n": 1}], "a"))
    print(peel(load(text)))


if __name__ == "__main__":
    main()

import json
from dataclasses import dataclass, field


@dataclass
class Flag:
    kind: str
    score: float
    tags: list[str] = field(default_factory=list)


@dataclass
class Report:
    flags: list[Flag]

    def shown(self) -> str:
        return json.dumps([f.__dict__ for f in self.flags])

    def first(self) -> str:
        return json.dumps(vars(self.flags[0]))


def main() -> None:
    report = Report([Flag("a", 1.5)])
    print(report.shown(), report.first())
    print({f.name for f in Flag.__dataclass_fields__.values()} == {"kind", "score", "tags"})


if __name__ == "__main__":
    main()

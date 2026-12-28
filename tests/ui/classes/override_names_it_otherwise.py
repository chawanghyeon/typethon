from typethon import inout


class Step:
    def apply(self, rows: inout[list[str]]) -> None:
        rows.append("base")


class Shown(Step):
    def apply(self, lines: list[str]) -> None:
        print("so far", len(lines), lines)


def run(steps: list[Step]) -> list[str]:
    rows = ["first"]
    for step in steps:
        step.apply(rows)
    return rows


def main() -> None:
    print(run([Step(), Shown(), Step()]))


if __name__ == "__main__":
    main()
